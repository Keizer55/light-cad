"""Projects & template variants (Enfoque 2): project.json + variant.json / meta.json.

Layout inside `projects/`:
- Standalone part (unchanged): `projects/<slug>/part.py` (+ optional `meta.json`)
- Project container (no top-level `def build(`):
    `projects/<project>/project.json`
    `projects/<project>/<part>/variant.json` (template instance with fixed/editable params)
    `projects/<project>/<part>/part.py` (custom code-backed part inside the project)

Schema matches `light-cad-server` (Projects · Parts · `locked` / `notes`).
This module intentionally does not import `light_cad.parts` at top level so `parts.py`,
`versions.py`, `identity.py`, and `spec.py` can depend on it without circular imports.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_FILE = "project.json"
VARIANT_FILE = "variant.json"
META_FILE = "meta.json"
PROJECT_SCHEMA = "light-cad/project@1"
VARIANT_SCHEMA = "light-cad/variant@1"

SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MAX_NAME_LEN = 120
MAX_DESCRIPTION_LEN = 500
MAX_NOTES_LEN = 1000


class ProjectError(ValueError):
    """Error raised when a project or variant operation is refused (`status` = HTTP code)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".tmp-{path.name}-{secrets.token_hex(4)}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json_dict(path: Path) -> dict | None:
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _has_build_script(folder: Path) -> bool:
    for path in folder.glob("*.py"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if "def build(" in path.read_text(encoding="utf-8"):
                return True
        except OSError:
            continue
    return False


def slugify(text: str) -> str:
    """Derive a safe lowercase ASCII slug from a display name."""
    folded = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-. ")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:64].strip("-.") or "item"


def validate_slug(value: object, label: str = "slug") -> str:
    """Validate one safe directory segment (no separators, no leading dot/underscore)."""
    if not isinstance(value, str) or not value:
        raise ProjectError(f"{label} must be a non-empty string", 400)
    if value.startswith(("_", ".")) or "/" in value or "\\" in value or value in (".", ".."):
        raise ProjectError(f"invalid {label}: {value!r}", 400)
    if not SEGMENT_RE.fullmatch(value):
        raise ProjectError(f"invalid {label}: {value!r}", 400)
    return value


def validate_piece_id(piece: object) -> str:
    """Validate a 1-segment standalone ID (`slug`) or 2-segment project ID (`project/part`)."""
    if not isinstance(piece, str) or not piece:
        raise ProjectError("piece must be a non-empty string", 400)
    if "\\" in piece:
        raise ProjectError(f"invalid piece name: {piece!r}", 400)
    parts = piece.split("/")
    if len(parts) not in (1, 2):
        raise ProjectError(f"invalid piece name: {piece!r}", 400)
    for segment in parts:
        validate_slug(segment, "piece segment")
    return piece


def _resolve_root(projects_dir: Path | None) -> Path:
    root = Path(projects_dir) if projects_dir is not None else ROOT / "projects"
    if not root.is_dir():
        raise FileNotFoundError(
            f"projects folder not found: {root} (pass projects_dir= with the folder that holds "
            "your parts, one subfolder per part)"
        )
    return root


def _safe_piece_folder(projects_dir: Path | None, piece: str) -> Path:
    piece = validate_piece_id(piece)
    root = _resolve_root(projects_dir).resolve()
    target = (root / piece).resolve()
    expected_parent = root if "/" not in piece else (root / piece.split("/")[0]).resolve()
    if target.parent != expected_parent:
        raise ProjectError(f"unsafe piece path: {piece!r}", 400)
    return target


def _safe_project_folder(projects_dir: Path | None, slug: str) -> Path:
    slug = validate_slug(slug, "project slug")
    root = _resolve_root(projects_dir).resolve()
    target = (root / slug).resolve()
    if target.parent != root:
        raise ProjectError(f"unsafe project path: {slug!r}", 400)
    return target


def is_project_dir(folder: Path) -> bool:
    """True when `folder` holds `project.json` and has no top-level `def build(` script."""
    if not folder.is_dir() or folder.is_symlink():
        return False
    if not (folder / PROJECT_FILE).is_file():
        return False
    if _has_build_script(folder):
        return False
    return True


def is_variant_dir(folder: Path) -> bool:
    """True when `folder` holds `variant.json` and no top-level `def build(` script."""
    if not folder.is_dir() or folder.is_symlink():
        return False
    return (folder / VARIANT_FILE).is_file() and not _has_build_script(folder)


def read_variant(piece: str, *, projects_dir: Path | None = None) -> dict | None:
    """Read `variant.json` for `piece` if it is a template variant, else None."""
    try:
        folder = _safe_piece_folder(projects_dir, piece)
    except (ProjectError, FileNotFoundError):
        return None
    if not is_variant_dir(folder):
        return None
    data = _read_json_dict(folder / VARIANT_FILE)
    if not data:
        return None
    template = data.get("template")
    if not isinstance(template, str) or not template:
        return None
    params = data.get("parameters")
    if not isinstance(params, dict):
        params = {}
    return {
        "schema": data.get("schema", VARIANT_SCHEMA),
        "id": piece,
        "name": str(data.get("name") or piece.split("/")[-1]),
        "template": template,
        "parameters": dict(params),
        "locked": bool(data.get("locked", False)),
        "notes": str(data.get("notes") or ""),
        "created_at": str(data.get("created_at") or ""),
    }


def read_piece_meta(piece: str, *, projects_dir: Path | None = None) -> dict:
    """Return normalized metadata (`name`, `locked`, `notes`, `template`, `is_variant`)."""
    variant = read_variant(piece, projects_dir=projects_dir)
    if variant is not None:
        return {
            "name": variant["name"],
            "template": variant["template"],
            "locked": variant["locked"],
            "notes": variant["notes"],
            "is_variant": True,
            "parameters": variant["parameters"],
            "created_at": variant["created_at"],
        }
    try:
        folder = _safe_piece_folder(projects_dir, piece)
    except (ProjectError, FileNotFoundError):
        return {
            "name": None,
            "template": None,
            "locked": False,
            "notes": "",
            "is_variant": False,
            "parameters": {},
            "created_at": "",
        }
    meta = _read_json_dict(folder / META_FILE) or {}
    return {
        "name": str(meta["name"]) if isinstance(meta.get("name"), str) and meta["name"] else None,
        "template": None,
        "locked": bool(meta.get("locked", False)),
        "notes": str(meta.get("notes") or ""),
        "is_variant": False,
        "parameters": {},
        "created_at": str(meta.get("created_at") or ""),
    }


def _project_part_ids(folder: Path, project_slug: str) -> list[str]:
    ids: list[str] = []
    for child in sorted(folder.iterdir(), key=lambda p: p.name):
        if child.is_symlink() or not child.is_dir() or child.name.startswith(("_", ".")):
            continue
        if is_variant_dir(child) or _has_build_script(child):
            ids.append(f"{project_slug}/{child.name}")
    return ids


def _build_project_record(folder: Path, slug: str, projects_dir: Path | None) -> dict:
    raw = _read_json_dict(folder / PROJECT_FILE) or {}
    part_ids = _project_part_ids(folder, slug)
    fixed_count = 0
    for pid in part_ids:
        if read_piece_meta(pid, projects_dir=projects_dir).get("locked"):
            fixed_count += 1
    return {
        "id": slug,
        "slug": slug,
        "name": str(raw.get("name") or slug),
        "description": str(raw.get("description") or ""),
        "created_at": str(raw.get("created_at") or ""),
        "part_ids": part_ids,
        "part_count": len(part_ids),
        "fixed_count": fixed_count,
        "editable_count": len(part_ids) - fixed_count,
    }


def list_projects(*, projects_dir: Path | None = None) -> list[dict]:
    """List all project container folders (`project.json`) with part counts."""
    root = _resolve_root(projects_dir)
    items: list[dict] = []
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.name.startswith(("_", ".")) or not is_project_dir(entry):
            continue
        items.append(_build_project_record(entry, entry.name, root))
    return items


def get_project(slug: str, *, projects_dir: Path | None = None) -> dict:
    """Return one project record or raise ProjectError(404)."""
    folder = _safe_project_folder(projects_dir, slug)
    if not is_project_dir(folder):
        raise ProjectError(f"project not found: {slug}", 404)
    return _build_project_record(folder, slug, _resolve_root(projects_dir))


def _clean_text(value: object, limit: int, label: str, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise ProjectError(f"{label} must be a string", 400)
    cleaned = value.strip()
    if not allow_empty and not cleaned:
        raise ProjectError(f"{label} is required", 400)
    if len(cleaned) > limit:
        raise ProjectError(f"{label} must be <= {limit} characters", 400)
    return cleaned


def create_project(
    name: str,
    description: str = "",
    slug: str | None = None,
    *,
    projects_dir: Path | None = None,
) -> dict:
    """Create `projects/<slug>/project.json` atomically."""
    root = _resolve_root(projects_dir)
    clean_name = _clean_text(name, MAX_NAME_LEN, "name", allow_empty=False)
    clean_desc = _clean_text(description, MAX_DESCRIPTION_LEN, "description")
    clean_slug = validate_slug(
        slug if slug is not None else slugify(clean_name), "project slug"
    )
    folder = _safe_project_folder(root, clean_slug)
    if folder.exists():
        raise ProjectError(f"folder already exists: {clean_slug}", 409)
    data = {
        "schema": PROJECT_SCHEMA,
        "id": clean_slug,
        "name": clean_name,
        "description": clean_desc,
        "created_at": _now_iso(),
    }
    _atomic_write_json(folder / PROJECT_FILE, data)
    return _build_project_record(folder, clean_slug, root)


def update_project(
    slug: str,
    *,
    name: str | None = None,
    description: str | None = None,
    projects_dir: Path | None = None,
) -> dict:
    """Update a project's `name` and/or `description`."""
    root = _resolve_root(projects_dir)
    folder = _safe_project_folder(root, slug)
    if not is_project_dir(folder):
        raise ProjectError(f"project not found: {slug}", 404)
    data = _read_json_dict(folder / PROJECT_FILE) or {"schema": PROJECT_SCHEMA, "id": slug}
    if name is not None:
        data["name"] = _clean_text(name, MAX_NAME_LEN, "name", allow_empty=False)
    if description is not None:
        data["description"] = _clean_text(description, MAX_DESCRIPTION_LEN, "description")
    _atomic_write_json(folder / PROJECT_FILE, data)
    return _build_project_record(folder, slug, root)


def delete_project(slug: str, *, projects_dir: Path | None = None) -> None:
    """Delete an empty project folder (refuses non-empty projects with 409)."""
    root = _resolve_root(projects_dir)
    folder = _safe_project_folder(root, slug)
    if not is_project_dir(folder):
        raise ProjectError(f"project not found: {slug}", 404)
    part_ids = _project_part_ids(folder, slug)
    if part_ids:
        raise ProjectError(
            f"project {slug!r} still contains {len(part_ids)} part(s); move or delete them first",
            409,
        )
    shutil.rmtree(folder)


def _unique_child_slug(parent: Path, base: str) -> str:
    candidate = validate_slug(slugify(base), "part slug")
    if not (parent / candidate).exists():
        return candidate
    for idx in range(2, 1000):
        numbered = f"{candidate[:58]}-{idx}"
        if not (parent / numbered).exists():
            return numbered
    raise ProjectError("could not allocate unique part slug", 409)


def _validate_template_params(
    template: str, parameters: dict | None, projects_dir: Path
) -> dict[str, object]:
    from light_cad.parts import RequestError, discover_params, validate_request

    if parameters is None:
        return {}
    if not isinstance(parameters, dict):
        raise ProjectError("parameters must be an object", 400)
    try:
        _, cleaned = validate_request(
            template, parameters, projects_dir=projects_dir, allow_locked=True
        )
    except RequestError as error:
        raise ProjectError(str(error), error.status) from error
    # Keep explicit defaults if caller passed keys matching template defaults (store cleanly)
    known = {p.name: p for p in discover_params(template, projects_dir=projects_dir)}
    merged = {**cleaned}
    for key, value in parameters.items():
        if key in known and key not in merged:
            merged[key] = known[key].default
    return merged


def create_variant(
    project: str,
    name: str,
    template: str,
    parameters: dict | None = None,
    *,
    locked: bool = False,
    notes: str = "",
    slug: str | None = None,
    projects_dir: Path | None = None,
) -> dict:
    """Create a template variant (`variant.json`) inside `projects/<project>/<slug>/`."""
    from light_cad.parts import piece_ids

    root = _resolve_root(projects_dir)
    project_folder = _safe_project_folder(root, project)
    if not is_project_dir(project_folder):
        raise ProjectError(f"project not found: {project}", 404)
    template = validate_piece_id(template)
    if "/" in template or template not in piece_ids(projects_dir=root):
        raise ProjectError(f"unknown standalone template: {template}", 404)
    template_folder = _safe_piece_folder(root, template)
    if is_variant_dir(template_folder):
        raise ProjectError("template must be a script-backed part", 400)

    clean_name = _clean_text(name, MAX_NAME_LEN, "name", allow_empty=False)
    clean_notes = _clean_text(notes, MAX_NOTES_LEN, "notes")
    if not isinstance(locked, bool):
        raise ProjectError("locked must be a boolean", 400)
    clean_params = _validate_template_params(template, parameters, root)
    part_slug = validate_slug(
        slug if slug is not None else slugify(clean_name), "part slug"
    )
    part_folder = project_folder / part_slug
    if part_folder.exists():
        raise ProjectError(f"part already exists: {project}/{part_slug}", 409)

    piece_id = f"{project}/{part_slug}"
    data = {
        "schema": VARIANT_SCHEMA,
        "id": piece_id,
        "name": clean_name,
        "template": template,
        "parameters": clean_params,
        "locked": locked,
        "notes": clean_notes,
        "created_at": _now_iso(),
    }
    _atomic_write_json(part_folder / VARIANT_FILE, data)
    return data


def update_variant(
    piece: str,
    *,
    name: str | None = None,
    parameters: dict | None = None,
    locked: bool | None = None,
    notes: str | None = None,
    projects_dir: Path | None = None,
) -> dict:
    """Update a variant (`variant.json`) or locking/notes metadata (`meta.json`) on a part."""
    root = _resolve_root(projects_dir)
    folder = _safe_piece_folder(root, piece)
    if not folder.is_dir() or folder.is_symlink():
        raise ProjectError(f"part not found: {piece}", 404)

    if is_variant_dir(folder):
        data = _read_json_dict(folder / VARIANT_FILE)
        if not data:
            raise ProjectError(f"invalid variant.json for {piece}", 422)
        was_locked = bool(data.get("locked", False))
        next_locked = was_locked if locked is None else locked
        if not isinstance(next_locked, bool):
            raise ProjectError("locked must be a boolean", 400)
        if parameters is not None:
            if was_locked and next_locked:
                raise ProjectError(
                    "Part is locked (Fixed). Unlock or duplicate it before changing parameters.",
                    409,
                )
            data["parameters"] = _validate_template_params(data["template"], parameters, root)
        if name is not None:
            data["name"] = _clean_text(name, MAX_NAME_LEN, "name", allow_empty=False)
        if notes is not None:
            data["notes"] = _clean_text(notes, MAX_NOTES_LEN, "notes")
        data["locked"] = next_locked
        _atomic_write_json(folder / VARIANT_FILE, data)
        return read_variant(piece, projects_dir=root)

    # Code-backed part: store editable lock/notes/name overrides in meta.json (never edit *.py).
    if parameters is not None:
        raise ProjectError("cannot overwrite parameters of a script-backed part via variant update", 400)
    meta = _read_json_dict(folder / META_FILE) or {}
    if name is not None:
        meta["name"] = _clean_text(name, MAX_NAME_LEN, "name", allow_empty=False)
    if notes is not None:
        meta["notes"] = _clean_text(notes, MAX_NOTES_LEN, "notes")
    if locked is not None:
        if not isinstance(locked, bool):
            raise ProjectError("locked must be a boolean", 400)
        meta["locked"] = locked
    meta.setdefault("created_at", _now_iso())
    _atomic_write_json(folder / META_FILE, meta)
    return {"id": piece, **read_piece_meta(piece, projects_dir=root)}


def duplicate_variant(
    source_piece: str,
    target_project: str | None = None,
    name: str | None = None,
    *,
    notes: str | None = None,
    slug: str | None = None,
    projects_dir: Path | None = None,
) -> dict:
    """Clone a variant or standalone template into an editable (`locked: False`) variant."""
    from light_cad.parts import piece_ids

    root = _resolve_root(projects_dir)
    source_piece = validate_piece_id(source_piece)
    if source_piece not in piece_ids(projects_dir=root):
        raise ProjectError(f"part not found: {source_piece}", 404)

    variant = read_variant(source_piece, projects_dir=root)
    if variant is not None:
        template = variant["template"]
        base_params = dict(variant["parameters"])
        default_name = f"{variant['name']} (copy)"
        default_notes = variant["notes"]
        default_project = source_piece.split("/")[0] if "/" in source_piece else None
    else:
        if "/" in source_piece:
            raise ProjectError("only template variants or standalone templates can be duplicated", 400)
        template = source_piece
        base_params = {}
        default_name = f"{source_piece} (copy)"
        default_notes = read_piece_meta(source_piece, projects_dir=root)["notes"]
        default_project = None

    project = target_project or default_project
    if not project:
        raise ProjectError("target project is required when duplicating a standalone template", 400)
    project_folder = _safe_project_folder(root, project)
    if not is_project_dir(project_folder):
        raise ProjectError(f"project not found: {project}", 404)

    clean_name = _clean_text(name if name else default_name, MAX_NAME_LEN, "name", allow_empty=False)
    clean_notes = _clean_text(default_notes if notes is None else notes, MAX_NOTES_LEN, "notes")
    part_slug = (
        validate_slug(slug, "part slug")
        if slug
        else _unique_child_slug(project_folder, clean_name)
    )
    return create_variant(
        project=project,
        name=clean_name,
        template=template,
        parameters=base_params,
        locked=False,
        notes=clean_notes,
        slug=part_slug,
        projects_dir=root,
    )


def delete_variant(piece: str, *, projects_dir: Path | None = None) -> None:
    """Delete a template variant folder (`variant.json`, no `*.py`)."""
    root = _resolve_root(projects_dir)
    folder = _safe_piece_folder(root, piece)
    if not is_variant_dir(folder):
        raise ProjectError("only template variants can be deleted with delete_variant", 400)
    shutil.rmtree(folder)
