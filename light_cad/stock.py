"""Local hardware and filament stock inventory (`stock.json`), stdlib-only.

Mirrors the exact canonical schema and validation rules of `light-cad-server/server/app/stock.py`.
Does not import `build123d` or `PIL` so `import light_cad` stays lazy and fast.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STOCK_FILE = ROOT / "stock.json"

SCHEMA = "light-cad/stock@1"
KINDS = ("hardware", "filament")
HARDWARE_CATEGORIES = (
    "fastener",
    "insert",
    "magnet",
    "connector",
    "bearing",
    "electronics",
    "other",
)
STATUSES = ("in_stock", "low", "out")

MAX_ITEMS = 500
MAX_BATCH = 30
MAX_NAME = 120
MAX_SPEC = 120
MAX_QUANTITY = 40
MAX_MATERIAL = 40
MAX_BRAND = 60
MAX_COLOR_NAME = 40
MAX_NOTES = 1000
MAX_URL = 500
MAX_MEASURES = 12
MAX_MEASURE_WHAT = 80
MAX_FILE_BYTES = 2 * 1024 * 1024

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_HARDWARE_ONLY = ("category", "measures")
_FILAMENT_ONLY = ("material", "brand", "color_name", "color_hex")
_COMMON_INPUT = ("id", "kind", "name", "status", "quantity", "spec", "notes", "url", "retired")
_ALL_INPUT = frozenset((*_COMMON_INPUT, *_HARDWARE_ONLY, *_FILAMENT_ONLY))
_STATUS_RANK = {"in_stock": 0, "low": 1, "out": 2}
_KIND_RANK = {"hardware": 0, "filament": 1}


class StockError(ValueError):
    """Error raised when a stock operation is refused (`status` = HTTP status code)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _is_link(path: Path) -> bool:
    isjunction = getattr(os.path, "isjunction", None)
    return path.is_symlink() or bool(isjunction and isjunction(path))


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def _natural_key(name: str) -> list:
    pieces = re.split(r"([0-9]+)", name.casefold())
    return [int(piece) if index % 2 else piece for index, piece in enumerate(pieces)]


def _clean_text(value: object, label: str, limit: int, *, multiline: bool = False) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise StockError(f"{label} must be text")
    text = value.replace("\r\n", "\n").replace("\r", "\n") if multiline else value
    for ch in text:
        if multiline and ch == "\n":
            continue
        if ord(ch) < 32 or ord(ch) == 127:
            raise StockError(f"{label} contains control characters")
    text = text.strip()
    if len(text) > limit:
        raise StockError(f"{label} must be at most {limit} characters")
    return text


def clean_url(value: object) -> str:
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise StockError("url must be text")
    url = value.strip()
    if not url:
        return ""
    if (
        len(url) > MAX_URL
        or any(ch.isspace() or not ch.isprintable() for ch in url)
        or not url.startswith("https://")
        or not urlsplit(url).netloc
    ):
        raise StockError(f"url must be an https:// link of at most {MAX_URL} characters")
    return url


def clean_color_hex(value: object) -> str:
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise StockError("color_hex must be text")
    code = value.strip()
    if not code:
        return ""
    if not _HEX_RE.fullmatch(code):
        raise StockError("color_hex must be empty or #rrggbb")
    return code.lower()


def clean_measures(value: object) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise StockError("measures must be a list")
    if len(value) > MAX_MEASURES:
        raise StockError(f"measures can hold at most {MAX_MEASURES} entries")
    result: list[dict] = []
    seen: set[str] = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise StockError("each measure must be an object")
        extra = set(entry) - {"what", "value_mm", "measured"}
        if extra:
            raise StockError(f"unknown measure field(s): {', '.join(sorted(extra))}")
        what = _clean_text(entry.get("what"), "measure what", MAX_MEASURE_WHAT)
        if not what:
            raise StockError("measure what is required")
        key = what.casefold()
        if key in seen:
            raise StockError(f"duplicate measure name: {what}")
        seen.add(key)
        raw_val = entry.get("value_mm")
        if isinstance(raw_val, bool) or not isinstance(raw_val, int | float):
            raise StockError(f"measure {what!r} value_mm must be a number")
        val = float(raw_val)
        if not math.isfinite(val) or not 0 < val <= 100_000:
            raise StockError(f"measure {what!r} value_mm must be between 0 and 100000")
        measured = entry.get("measured", False)
        if type(measured) is not bool:
            raise StockError(f"measure {what!r} measured must be true or false")
        result.append({"what": what, "value_mm": val, "measured": measured})
    return result


def _validate_enum(value: object, allowed: tuple[str, ...], label: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise StockError(f"{label} must be one of: {', '.join(allowed)}")
    return value


def _check_cross_kind(kind: str, data: dict) -> None:
    if kind == "hardware":
        for field in _FILAMENT_ONLY:
            if field in data and data[field] not in (None, ""):
                raise StockError(f"{field} is only allowed for filament items")
    else:
        if "category" in data and data["category"] not in (None, ""):
            raise StockError("category is only allowed for hardware items")
        if "measures" in data and data["measures"] not in (None, []):
            raise StockError("measures are only allowed for hardware items")


def _normalize_create(data: dict, now: float, *, item_id: str | None = None) -> dict:
    if not isinstance(data, dict):
        raise StockError("item must be an object")
    extra = set(data) - _ALL_INPUT
    if extra:
        raise StockError(f"unknown stock field(s): {', '.join(sorted(extra))}")
    kind = _validate_enum(data.get("kind"), KINDS, "kind")
    _check_cross_kind(kind, data)
    name = _clean_text(data.get("name"), "name", MAX_NAME)
    if not name:
        raise StockError("name is required")
    status = (
        "in_stock"
        if data.get("status") is None
        else _validate_enum(data["status"], STATUSES, "status")
    )
    quantity = _clean_text(data.get("quantity", ""), "quantity", MAX_QUANTITY)
    spec = _clean_text(data.get("spec", ""), "spec", MAX_SPEC)
    notes = _clean_text(data.get("notes", ""), "notes", MAX_NOTES, multiline=True)
    url = clean_url(data.get("url", ""))
    retired = data.get("retired", False)
    if retired is None:
        retired = False
    if type(retired) is not bool:
        raise StockError("retired must be true or false")

    created_at = now
    updated_at = now
    item = {
        "id": item_id or uuid.uuid4().hex,
        "kind": kind,
        "name": name,
        "status": status,
        "quantity": quantity,
        "spec": spec,
        "notes": notes,
        "url": url,
        "retired": retired,
        "created_at": created_at,
        "updated_at": updated_at,
    }
    if kind == "hardware":
        raw_cat = data.get("category")
        category = (
            "other"
            if raw_cat is None or raw_cat == ""
            else _validate_enum(raw_cat, HARDWARE_CATEGORIES, "category")
        )
        item["category"] = category
        item["measures"] = clean_measures(data.get("measures", []))
    else:
        material = _clean_text(data.get("material"), "material", MAX_MATERIAL)
        if not material:
            raise StockError("material is required for filament items")
        item["material"] = material
        item["brand"] = _clean_text(data.get("brand", ""), "brand", MAX_BRAND)
        item["color_name"] = _clean_text(data.get("color_name", ""), "color_name", MAX_COLOR_NAME)
        item["color_hex"] = clean_color_hex(data.get("color_hex", ""))
    return item


def _normalize_update(existing: dict, data: dict, now: float) -> dict:
    if not isinstance(data, dict):
        raise StockError("item must be an object")
    extra = set(data) - _ALL_INPUT
    if extra:
        raise StockError(f"unknown stock field(s): {', '.join(sorted(extra))}")
    kind = existing["kind"]
    if "kind" in data and data["kind"] is not None and data["kind"] != kind:
        raise StockError("kind cannot be changed after creation")
    _check_cross_kind(kind, data)
    updated = dict(existing)
    if "name" in data and data["name"] is not None:
        name = _clean_text(data["name"], "name", MAX_NAME)
        if not name:
            raise StockError("name cannot be empty")
        updated["name"] = name
    if "status" in data and data["status"] is not None:
        updated["status"] = _validate_enum(data["status"], STATUSES, "status")
    if "quantity" in data and data["quantity"] is not None:
        updated["quantity"] = _clean_text(data["quantity"], "quantity", MAX_QUANTITY)
    if "spec" in data and data["spec"] is not None:
        updated["spec"] = _clean_text(data["spec"], "spec", MAX_SPEC)
    if "notes" in data and data["notes"] is not None:
        updated["notes"] = _clean_text(data["notes"], "notes", MAX_NOTES, multiline=True)
    if "url" in data and data["url"] is not None:
        updated["url"] = clean_url(data["url"])
    if "retired" in data and data["retired"] is not None:
        if type(data["retired"]) is not bool:
            raise StockError("retired must be true or false")
        updated["retired"] = data["retired"]

    if kind == "hardware":
        if "category" in data and data["category"] is not None:
            updated["category"] = _validate_enum(
                data["category"], HARDWARE_CATEGORIES, "category"
            )
        if "measures" in data and data["measures"] is not None:
            updated["measures"] = clean_measures(data["measures"])
    else:
        if "material" in data and data["material"] is not None:
            material = _clean_text(data["material"], "material", MAX_MATERIAL)
            if not material:
                raise StockError("material cannot be empty")
            updated["material"] = material
        if "brand" in data and data["brand"] is not None:
            updated["brand"] = _clean_text(data["brand"], "brand", MAX_BRAND)
        if "color_name" in data and data["color_name"] is not None:
            updated["color_name"] = _clean_text(
                data["color_name"], "color_name", MAX_COLOR_NAME
            )
        if "color_hex" in data and data["color_hex"] is not None:
            updated["color_hex"] = clean_color_hex(data["color_hex"])
    updated["updated_at"] = now
    return updated


def _public_item(item: dict, *, compact: bool = False) -> dict:
    if item["kind"] == "hardware":
        out = {
            "id": item["id"],
            "kind": "hardware",
            "name": item["name"],
            "category": item.get("category", "other"),
            "status": item["status"],
            "quantity": item.get("quantity", ""),
            "spec": item.get("spec", ""),
            "measures": [dict(m) for m in item.get("measures", [])],
            "notes": item.get("notes", ""),
            "url": item.get("url", ""),
            "retired": bool(item.get("retired", False)),
            "created_at": item.get("created_at", 0.0),
            "updated_at": item.get("updated_at", 0.0),
        }
    else:
        out = {
            "id": item["id"],
            "kind": "filament",
            "name": item["name"],
            "material": item.get("material", ""),
            "brand": item.get("brand", ""),
            "color_name": item.get("color_name", ""),
            "color_hex": item.get("color_hex", ""),
            "status": item["status"],
            "quantity": item.get("quantity", ""),
            "spec": item.get("spec", ""),
            "notes": item.get("notes", ""),
            "url": item.get("url", ""),
            "retired": bool(item.get("retired", False)),
            "created_at": item.get("created_at", 0.0),
            "updated_at": item.get("updated_at", 0.0),
        }
    if not compact:
        return out
    omit_empty = ("quantity", "spec", "notes", "url", "brand", "color_name", "color_hex")
    trimmed = {}
    for key, value in out.items():
        if key in omit_empty and value == "":
            continue
        if key == "measures" and not value:
            continue
        if key == "retired" and not value:
            continue
        trimmed[key] = value
    return trimmed


def _sort_key(item: dict) -> tuple:
    group = item.get("category", "") if item["kind"] == "hardware" else item.get("material", "")
    return (
        _STATUS_RANK.get(item.get("status", "out"), 9),
        _KIND_RANK.get(item["kind"], 9),
        group.casefold(),
        _natural_key(item.get("name", "")),
        item.get("created_at", 0.0),
    )


def _compute_counts(items: list[dict]) -> dict:
    available = [
        item
        for item in items
        if not item.get("retired") and item.get("status") in ("in_stock", "low")
    ]
    hardware = [item for item in available if item["kind"] == "hardware"]
    filaments = [item for item in available if item["kind"] == "filament"]
    categories = sorted({item["category"] for item in hardware if item.get("category")})
    materials = sorted({item["material"] for item in filaments if item.get("material")})
    return {
        "hardware": len(hardware),
        "filament": len(filaments),
        "categories": categories,
        "materials": materials,
    }


def _matches_query(item: dict, tokens: list[str]) -> bool:
    if not tokens:
        return True
    parts = [
        item.get("name", ""),
        item.get("spec", ""),
        item.get("category", ""),
        item.get("material", ""),
        item.get("brand", ""),
        item.get("color_name", ""),
        item.get("notes", ""),
        item.get("quantity", ""),
        *(m.get("what", "") for m in item.get("measures", [])),
    ]
    haystack = _fold(" ".join(str(p) for p in parts if p))
    return all(token in haystack for token in tokens)


def _read_store(stock_file: Path) -> list[dict]:
    path = Path(stock_file)
    if _is_link(path) or (path.parent.exists() and _is_link(path.parent)):
        raise StockError("stock file must not be a symlink", 400)
    if not path.exists():
        return []
    if not path.is_file():
        raise StockError("stock path is not a regular file", 400)
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise StockError("stock file is too large", 413)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise StockError(f"could not read stock file: {error}", 500) from error
    if (
        not isinstance(raw, dict)
        or raw.get("schema") != SCHEMA
        or not isinstance(raw.get("items"), list)
    ):
        raise StockError(f"stock file does not match {SCHEMA}", 500)
    return [
        entry
        for entry in raw["items"]
        if isinstance(entry, dict) and entry.get("kind") in KINDS
    ]


def _write_store(stock_file: Path, items: list[dict]) -> None:
    path = Path(stock_file)
    if _is_link(path) or (path.parent.exists() and _is_link(path.parent)):
        raise StockError("stock file must not be a symlink", 400)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": SCHEMA, "items": items}
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if len(encoded.encode("utf-8")) > MAX_FILE_BYTES:
        raise StockError("stock file exceeds size limit", 413)
    tmp = path.with_name(f".tmp-{path.name}-{secrets.token_hex(6)}")
    try:
        tmp.write_text(encoded, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def validate_restore_item(raw: object, now: float | None = None) -> dict:
    """Validate an untrusted item from a backup ZIP and return a fresh copy with a new ID."""
    if not isinstance(raw, dict):
        raise StockError("stock item must be an object")
    cleaned = {k: v for k, v in raw.items() if k in _ALL_INPUT and k != "id"}
    item = _normalize_create(cleaned, time.time() if now is None else now)
    created = raw.get("created_at")
    updated = raw.get("updated_at")
    if (
        isinstance(created, int | float)
        and not isinstance(created, bool)
        and math.isfinite(created)
    ):
        item["created_at"] = float(created)
    if (
        isinstance(updated, int | float)
        and not isinstance(updated, bool)
        and math.isfinite(updated)
    ):
        item["updated_at"] = float(updated)
    return item


def list_stock(
    *,
    stock_file: Path = STOCK_FILE,
    kind: str | None = None,
    category: str | None = None,
    material: str | None = None,
    query: str | None = None,
    include_out: bool = False,
    include_retired: bool = False,
    compact: bool = False,
) -> dict:
    if kind is not None and kind != "":
        _validate_enum(kind, KINDS, "kind")
    if category is not None and category != "":
        _validate_enum(category, HARDWARE_CATEGORIES, "category")
    all_items = _read_store(stock_file)
    counts = _compute_counts(all_items)
    tokens = _fold(query).split() if query else []
    mat_fold = _fold(material.strip()) if material and material.strip() else ""

    filtered = []
    for item in all_items:
        if not include_retired and item.get("retired"):
            continue
        if not include_out and item.get("status") == "out":
            continue
        if kind and item["kind"] != kind:
            continue
        if category and (item["kind"] != "hardware" or item.get("category") != category):
            continue
        if mat_fold and (
            item["kind"] != "filament" or mat_fold not in _fold(item.get("material", ""))
        ):
            continue
        if not _matches_query(item, tokens):
            continue
        filtered.append(item)

    filtered.sort(key=_sort_key)
    return {
        "items": [_public_item(item, compact=compact) for item in filtered],
        "counts": counts,
    }


def get_item(item_id: str, *, stock_file: Path = STOCK_FILE) -> dict:
    if not isinstance(item_id, str) or not item_id.strip():
        raise StockError("item id is required", 400)
    for item in _read_store(stock_file):
        if item.get("id") == item_id:
            return _public_item(item)
    raise StockError("stock item not found", 404)


def save_items(items: list[dict], *, stock_file: Path = STOCK_FILE) -> list[dict]:
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BATCH:
        raise StockError(f"items must be a list of 1 to {MAX_BATCH} entries")
    current = _read_store(stock_file)
    index_by_id = {
        item["id"]: i for i, item in enumerate(current) if isinstance(item.get("id"), str)
    }
    now = time.time()
    working = [dict(item) for item in current]
    saved_ids: list[str] = []

    for entry in items:
        if not isinstance(entry, dict):
            raise StockError("each stock item must be an object")
        item_id = entry.get("id")
        if item_id is None or item_id == "":
            created = _normalize_create({k: v for k, v in entry.items() if k != "id"}, now)
            if len(working) >= MAX_ITEMS:
                raise StockError(f"stock limit of {MAX_ITEMS} items reached", 413)
            working.append(created)
            index_by_id[created["id"]] = len(working) - 1
            saved_ids.append(created["id"])
        else:
            if not isinstance(item_id, str) or item_id not in index_by_id:
                raise StockError(f"stock item not found: {item_id!r}", 404)
            pos = index_by_id[item_id]
            updated = _normalize_update(working[pos], entry, now)
            working[pos] = updated
            saved_ids.append(updated["id"])

    _write_store(stock_file, working)
    by_id = {item["id"]: item for item in working}
    return [_public_item(by_id[item_id]) for item_id in saved_ids]


def save_item(data: dict, *, stock_file: Path = STOCK_FILE) -> dict:
    return save_items([data], stock_file=stock_file)[0]


def delete_item(item_id: str, *, stock_file: Path = STOCK_FILE) -> dict:
    if not isinstance(item_id, str) or not item_id.strip():
        raise StockError("item id is required", 400)
    current = _read_store(stock_file)
    kept = [item for item in current if item.get("id") != item_id]
    if len(kept) == len(current):
        raise StockError("stock item not found", 404)
    _write_store(stock_file, kept)
    return {"deleted": item_id}


def stock_summary(*, stock_file: Path = STOCK_FILE) -> dict:
    return _compute_counts(_read_store(stock_file))


def format_markdown(items: list[dict], counts: dict | None = None) -> str:
    """Compact Markdown overview grouped by hardware categories and filament materials."""
    if counts is None:
        counts = _compute_counts(items)
    lines = ["# Stock (hardware & filament)", ""]
    if not items:
        lines.append("No available stock items recorded.")
        return "\n".join(lines) + "\n"
    lines.append(
        f"Available: {counts['hardware']} hardware, {counts['filament']} filament."
    )
    hardware = [item for item in items if item["kind"] == "hardware"]
    filaments = [item for item in items if item["kind"] == "filament"]

    if hardware:
        lines += ["", "## Hardware"]
        by_cat: dict[str, list[dict]] = {}
        for item in hardware:
            by_cat.setdefault(item.get("category", "other"), []).append(item)
        for cat in sorted(by_cat):
            lines.append(f"### {cat}")
            for item in by_cat[cat]:
                extras = [item["status"]]
                if item.get("spec"):
                    extras.append(item["spec"])
                if item.get("quantity"):
                    extras.append(item["quantity"])
                line = f"- **{item['name']}** ({', '.join(extras)})"
                measures = item.get("measures") or []
                if measures:
                    m_text = "; ".join(
                        f"{m['what']}: {m['value_mm']:g} mm"
                        f" ({'measured' if m.get('measured') else 'nominal'})"
                        for m in measures
                    )
                    line += f" — {m_text}"
                if item.get("notes"):
                    line += f" · {' '.join(item['notes'].split())}"
                lines.append(line)

    if filaments:
        lines += ["", "## Filaments"]
        for item in filaments:
            parts = [item["status"], item.get("material", "")]
            if item.get("brand"):
                parts.append(item["brand"])
            if item.get("color_name"):
                parts.append(item["color_name"])
            if item.get("quantity"):
                parts.append(item["quantity"])
            line = f"- **{item['name']}** ({', '.join(p for p in parts if p)})"
            if item.get("notes"):
                line += f" · {' '.join(item['notes'].split())}"
            lines.append(line)
    return "\n".join(lines) + "\n"


# Public lazy-export aliases matching light_cad/__init__.py
save_stock_item = save_item
save_stock_items = save_items
delete_stock_item = delete_item
