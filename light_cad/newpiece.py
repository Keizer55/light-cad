"""Draft of a new piece written from the catalog's «Nueva pieza» form.

`create_draft(request, projects_dir)` validates a JSON request (strict schema, unknown keys
refused), cleans every image, checks every 3D model and writes `projects/<slug>/README.md` plus the
images and `modelos/`. A draft has
no script: `light_cad.parts.piece_ids()` lists only folders with a `build()`, so a draft never
reaches the catalog, the slicer or the tests until an AI agent (`new-piece` skill /
`/new-piece <slug>`) models it.

Nothing in the request is a path or code:

- the slug must match `^[a-z0-9]+(-[a-z0-9]+)*$`, so it cannot hold a separator, a dot or a
  drive letter, and Windows device names (con, nul, com1...) are refused;
- image file names are generated here (`boceto.jpg`, `referencia-2.jpg`...), never taken from
  the client; the format is detected from the bytes by Pillow (JPEG, PNG or WebP only), the image
  is re-encoded as a new JPEG so EXIF (GPS included), XMP, ICC and comments are gone, rotated
  according to its EXIF orientation, shrunk to `MAX_SIDE` and kept under `MAX_OUT_BYTES`;
- 3D models (decision 2026-12-04) are named here too (`modelos/modelo-1.stl`...) and recognised
  from their bytes, never from the client's file name: an STL (binary or ASCII) is parsed with
  numpy by `light_cad.refmodel` and rewritten as a new binary STL (the header and attributes are
  dropped); a STEP only has its header and trailer checked, its text is kept as sent and no CAD
  kernel reads it here. `modelos/` is in `.gitignore`: a third party's model may not be ours to
  publish, and it can weigh tens of MB;
- user text goes through `escape_markdown`, so it cannot add tables, headings, links, images or
  HTML to the README the catalog renders;
- the folder is built under a hidden temporary name inside `projects_dir` and renamed in one
  step; any failure removes it. An existing folder (any letter case) is never touched (409).

Only `projects_dir/<slug>/` is written, and only README.md, images and `modelos/`. Pillow and
numpy are the only dependencies.
"""

import base64
import binascii
import io
import math
import os
import re
import secrets
import shutil
import unicodedata
import warnings
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from light_cad import refmodel

SLUG_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_SLUG = 50
# Device names Windows refuses as a file or folder name (with or without extension).
WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{n}" for n in range(1, 10)}
    | {f"lpt{n}" for n in range(1, 10)}
)

MATERIALS = {
    "PLA": "PLA",
    "PETG": "PETG",
    "other": "other (ask the user which)",
    "unknown": "❓ the user does not know; propose one and ask",
}
MAX_NAME = 80
MAX_PURPOSE = 4000
MAX_CAPTION = 200
MAX_WHAT = 120
MAX_WHY = 300
MAX_MEASURES = 30
MAX_IMAGES = 10
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # decoded, as sent
MAX_PIXELS = 50_000_000  # width x height of what is decoded
MAX_SIDE = 2400  # px, long side of what is written
MAX_OUT_BYTES = 2_000_000  # the repo keeps images in git: "up to ~2 MB" (README.md)
MIN_SIDE = 600  # px, below this the image is refused instead of shrunk further
JPEG_QUALITIES = (88, 82, 76, 70, 62, 55)
ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP"]
PENDING = "❓ ask the user"
MAX_MODELS = 3
MAX_MODEL_BYTES = 25 * 1024 * 1024  # decoded, as sent
MAX_MODEL_NAME = 120
MODELS_DIR = "modelos"  # in .gitignore
MODEL_ROLES = {
    "fit": "The object the part must hold or fit",
    "reference": "A design reference: ideas only, its geometry is not copied",
}
# Largest request body the server reads for this route: 40 MB for the images as base64 and the
# form text (as before the models), plus the models as base64 and 1 MB to spare. web/app.js
# (NEW_MAX_BODY_BYTES) uses the same sum.
MAX_BODY = 40 * 2**20 + -(-MAX_MODELS * MAX_MODEL_BYTES * 4 // 3) + 2**20
KEYS = {"name", "slug", "purpose", "material", "measures", "images", "models"}
MEASURE_KEYS = {"what", "value", "tolerance", "why"}
IMAGE_KEYS = {"data", "caption"}
MODEL_KEYS = {"data", "name", "role", "caption"}


class NewPieceError(ValueError):
    """A request that must be refused; `status` is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------- text ----------


def clean_text(value: object, field: str, limit: int, multiline: bool = False) -> str:
    """The text of a form field, without control or invisible characters, stripped.

    Single-line fields get their line breaks turned into spaces. Raises 400 when `value` is not
    a string and 422 when it is longer than `limit`.
    """
    if not isinstance(value, str):
        raise NewPieceError(f"{field} must be a string")
    if len(value) > limit * 2:  # cheap bound before the per-character work below
        raise NewPieceError(f"{field} is longer than {limit} characters", 422)
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n")
    value = value.replace("\u2029", "\n").replace("\x85", "\n")
    out = []
    for char in value:
        if char in "\n\t":
            out.append(char)
        elif ord(char) < 32 or ord(char) == 127:
            continue
        elif char == "\u00a0":
            out.append(" ")
        elif _is_invisible(char):
            continue
        else:
            out.append(char)
    text = "".join(out)
    text = re.sub(r"[ \t]+", " ", text)
    if multiline:
        text = re.sub(r" ?\n ?", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    else:
        text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        raise NewPieceError(f"{field} is longer than {limit} characters", 422)
    return text


def _is_invisible(char: str) -> bool:
    return unicodedata.category(char) in {"Cf", "Cs", "Co", "Cn"}


_PUNCTUATION = re.compile(r"""[!-/:-@\[-`{-~]""")


def escape_markdown(text: str) -> str:
    """`text` with every ASCII punctuation character backslash-escaped.

    CommonMark and GFM render `\\` + punctuation as the literal character, so the text shows as
    typed but cannot open a table cell, heading, list, link, image, code span, autolink or HTML
    tag. Line breaks are kept (the caller prefixes each line).
    """
    escaped = _PUNCTUATION.sub(lambda match: "\\" + match.group(0), text)
    # `www.` is autolinked by GFM without any other syntax.
    return re.sub(r"(?i)\b(www)\.", r"\1\\.", escaped)


def slug_problem(slug: object) -> str | None:
    """Why `slug` cannot be a folder name here, or None."""
    if not isinstance(slug, str):
        return "slug must be a string"
    if not slug or len(slug) > MAX_SLUG:
        return f"slug must have 1 to {MAX_SLUG} characters"
    if not SLUG_RE.fullmatch(slug):
        return "slug may only hold lowercase letters, digits and single hyphens between them"
    if slug in WINDOWS_RESERVED:
        return f"slug {slug} is a reserved name on Windows"
    return None


# ---------- request ----------


def _number(value: object, field: str, low: float, high: float, allow_zero: bool) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise NewPieceError(f"{field} must be a number or null")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise NewPieceError(f"{field} must be finite")
    if not (low <= value <= high) or (value == 0 and not allow_zero):
        raise NewPieceError(f"{field} must be between {low:g} and {high:g}", 422)
    return float(value)


def validate_request(request: object) -> dict:
    """Check a request and return it cleaned: str fields, measure rows, base64 image strings.

    Images are only checked for shape here; `process_image` decodes them.
    """
    if not isinstance(request, dict):
        raise NewPieceError("send a JSON object")
    unknown = sorted(set(request) - KEYS)
    if unknown:
        raise NewPieceError(f"unknown field: {', '.join(map(str, unknown))[:60]}")
    missing = sorted({"name", "slug"} - set(request))
    if missing:
        raise NewPieceError(f"missing field: {', '.join(missing)}")

    problem = slug_problem(request["slug"])
    if problem:
        raise NewPieceError(problem, 422)
    name = clean_text(request["name"], "name", MAX_NAME)
    if not name:
        raise NewPieceError("name is empty", 422)
    purpose = clean_text(request.get("purpose", ""), "purpose", MAX_PURPOSE, multiline=True)
    material = request.get("material", "unknown")
    if not isinstance(material, str) or material not in MATERIALS:
        raise NewPieceError(f"material must be one of {', '.join(MATERIALS)}")

    rows = request.get("measures", [])
    if not isinstance(rows, list):
        raise NewPieceError("measures must be a list")
    if len(rows) > MAX_MEASURES:
        raise NewPieceError(f"at most {MAX_MEASURES} measures", 422)
    measures = []
    for index, row in enumerate(rows, start=1):
        label = f"measures[{index}]"
        if not isinstance(row, dict):
            raise NewPieceError(f"{label} must be an object")
        extra = sorted(set(row) - MEASURE_KEYS)
        if extra:
            raise NewPieceError(f"unknown field in {label}: {', '.join(map(str, extra))[:60]}")
        clean = {
            "what": clean_text(row.get("what", ""), f"{label}.what", MAX_WHAT),
            "value": _number(row.get("value"), f"{label}.value", 0, 100_000, allow_zero=False),
            "tolerance": _number(
                row.get("tolerance"), f"{label}.tolerance", 0, 1_000, allow_zero=True
            ),
            "why": clean_text(row.get("why", ""), f"{label}.why", MAX_WHY),
        }
        if (
            clean["what"]
            or clean["why"]
            or clean["value"] is not None
            or clean["tolerance"] is not None
        ):
            measures.append(clean)

    items = request.get("images", [])
    if not isinstance(items, list):
        raise NewPieceError("images must be a list")
    if len(items) > MAX_IMAGES:
        raise NewPieceError(f"at most {MAX_IMAGES} images", 422)
    images = []
    for index, item in enumerate(items, start=1):
        label = f"images[{index}]"
        if not isinstance(item, dict) or set(item) - IMAGE_KEYS or "data" not in item:
            raise NewPieceError(f'{label} must be {{"data": base64, "caption": text}}')
        if not isinstance(item["data"], str):
            raise NewPieceError(f"{label}.data must be a base64 string")
        if len(item["data"]) > MAX_IMAGE_BYTES * 4 // 3 + 16:
            raise NewPieceError(f"{label} is larger than {MAX_IMAGE_BYTES // 2**20} MB", 413)
        caption = clean_text(item.get("caption", ""), f"{label}.caption", MAX_CAPTION)
        images.append({"data": item["data"], "caption": caption})

    items = request.get("models", [])
    if not isinstance(items, list):
        raise NewPieceError("models must be a list")
    if len(items) > MAX_MODELS:
        raise NewPieceError(f"at most {MAX_MODELS} models", 422)
    models = []
    for index, item in enumerate(items, start=1):
        label = f"models[{index}]"
        if not isinstance(item, dict) or set(item) - MODEL_KEYS or "data" not in item:
            raise NewPieceError(
                f'{label} must be {{"data": base64, "name": text, "role": "fit" or "reference",'
                ' "caption": text}'
            )
        if not isinstance(item["data"], str):
            raise NewPieceError(f"{label}.data must be a base64 string")
        if len(item["data"]) > MAX_MODEL_BYTES * 4 // 3 + 16:
            raise NewPieceError(f"{label} is larger than {MAX_MODEL_BYTES // 2**20} MB", 413)
        role = item.get("role", "fit")
        if not isinstance(role, str) or role not in MODEL_ROLES:
            raise NewPieceError(f"{label}.role must be one of {', '.join(MODEL_ROLES)}")
        models.append(
            {
                "data": item["data"],
                "name": clean_text(item.get("name", ""), f"{label}.name", MAX_MODEL_NAME),
                "role": role,
                "caption": clean_text(item.get("caption", ""), f"{label}.caption", MAX_CAPTION),
            }
        )

    return {
        "name": name,
        "slug": request["slug"],
        "purpose": purpose,
        "material": material,
        "measures": measures,
        "images": images,
        "models": models,
    }


# ---------- images ----------


def _flatten(image: Image.Image) -> Image.Image:
    """RGB copy of `image` with transparency flattened on white and no metadata at all."""
    if image.mode.startswith("I;16"):
        image = image.convert("I")
    if image.mode in ("I", "F"):
        # Deep grayscale: stretch to 8 bits instead of letting the conversion clip to white.
        low, high = image.getextrema()
        scale = 255.0 / (high - low) if high > low else 1.0
        image = image.point(lambda value: value * scale - low * scale).convert("L")
    has_alpha = image.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (
        image.mode == "P" and "transparency" in image.info
    )
    if has_alpha:
        rgba = image.convert("RGBA")
        base = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        base.alpha_composite(rgba)
        image = base
    rgb = image.convert("RGB")
    clean = Image.new("RGB", rgb.size)  # a new image carries no .info: nothing to leak
    clean.paste(rgb)
    return clean


def process_image(data: str, label: str = "image") -> bytes:
    """Decode a base64 image and return it as a clean JPEG (see the module docstring).

    Raises NewPieceError: 400 for invalid base64, 413 over `MAX_IMAGE_BYTES`, 415 for anything
    that is not a JPEG, PNG or WebP (SVG and GIF included), 422 for too many pixels, a damaged
    file or an image that cannot be kept under `MAX_OUT_BYTES`.
    """
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise NewPieceError(f"{label} is not valid base64") from error
    if not raw:
        raise NewPieceError(f"{label} is empty", 422)
    if len(raw) > MAX_IMAGE_BYTES:
        raise NewPieceError(f"{label} is larger than {MAX_IMAGE_BYTES // 2**20} MB", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(raw), formats=ALLOWED_FORMATS)
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise NewPieceError(
                    f"{label} has {width * height / 1e6:.0f} megapixels; the limit is "
                    f"{MAX_PIXELS // 1_000_000}",
                    422,
                )
            image.load()  # the first frame only; a truncated file raises here
            image = ImageOps.exif_transpose(image)
            flat = _flatten(image)
    except NewPieceError:
        raise
    except UnidentifiedImageError as error:
        raise NewPieceError(f"{label} is not a JPEG, PNG or WebP image", 415) from error
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise NewPieceError(f"{label} has too many pixels", 422) from error
    except (OSError, ValueError, SyntaxError, EOFError, MemoryError) as error:
        raise NewPieceError(f"{label} is damaged or cannot be read", 422) from error
    return _encode(flat, label)


def _encode(image: Image.Image, label: str) -> bytes:
    """JPEG of `image` at most MAX_SIDE px on the long side and MAX_OUT_BYTES in size."""
    side = max(image.size)
    if side > MAX_SIDE:
        factor = MAX_SIDE / side
        image = image.resize(
            (max(1, round(image.width * factor)), max(1, round(image.height * factor))),
            Image.Resampling.LANCZOS,
        )
    while True:
        for quality in JPEG_QUALITIES:
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=quality, optimize=True)
            if buffer.tell() <= MAX_OUT_BYTES:
                return buffer.getvalue()
        side = max(image.size)
        if side <= MIN_SIDE:
            raise NewPieceError(f"{label} cannot be kept under 2 MB", 422)
        factor = max(MIN_SIDE / side, 0.8)
        image = image.resize(
            (max(1, round(image.width * factor)), max(1, round(image.height * factor))),
            Image.Resampling.LANCZOS,
        )


def image_name(position: int) -> str:
    """Generated file name: the first image is the main sketch."""
    return "boceto.jpg" if position == 1 else f"referencia-{position}.jpg"


# ---------- 3D models ----------


def process_model(data: str, label: str = "model") -> tuple[str, bytes, dict]:
    """Decode a base64 3D model; returns (extension, bytes to write, facts for the README).

    STL comes back rewritten as a clean binary STL, with its triangle count and bounding box; STEP
    comes back as sent, with no facts (nothing here reads its geometry). Raises NewPieceError: 400
    for invalid base64, 413 over `MAX_MODEL_BYTES`, 415 for anything that is not STL or STEP, 422
    for a damaged or oversized model.
    """
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise NewPieceError(f"{label} is not valid base64") from error
    if not raw:
        raise NewPieceError(f"{label} is empty", 422)
    if len(raw) > MAX_MODEL_BYTES:
        raise NewPieceError(f"{label} is larger than {MAX_MODEL_BYTES // 2**20} MB", 413)
    kind = refmodel.detect_format(raw)
    if kind is None:
        raise NewPieceError(f"{label} is not an STL or STEP model", 415)
    try:
        if kind == "step":
            refmodel.check_step(raw)
            return "step", raw, {}
        triangles = refmodel.read_stl(raw)
        low, high = refmodel.bounding_box(triangles)
        out = refmodel.binary_stl(triangles)
    except ValueError as error:
        raise NewPieceError(f"{label}: {error}", 422) from error
    except MemoryError as error:
        raise NewPieceError(f"{label} is too large to read", 422) from error
    size = tuple(b - a for a, b in zip(low, high, strict=True))
    return "stl", out, {"triangles": len(triangles), "size": size}


def model_name(position: int, extension: str) -> str:
    """Generated path of a model inside the draft folder."""
    return f"{MODELS_DIR}/modelo-{position}.{extension}"


def _model_rows(clean: dict, models: list[tuple[str, dict]]) -> list[str]:
    lines = [
        "## Reference models",
        "",
    ]
    if not models:
        return [*lines, "No 3D model was attached to the form.", ""]
    lines += [
        f"Files in `{MODELS_DIR}/`, which is **not in git** (`.gitignore`): a third party's model "
        "may not be ours to publish. If a file is missing, ask the user for it. Sizes are of the "
        "file as stored: an STL has no unit and is read as mm, so check one size against the "
        "real object with the calipers before trusting it. A model never replaces a critical "
        "measure: those are measured on the object.",
        "",
        "| File | What it is | Original name | Size X × Y × Z (mm, as stored) | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for (name, facts), item in zip(models, clean["models"], strict=True):
        if facts:
            size = " × ".join(f"{value:.1f}" for value in facts["size"])
            size += f" ({facts['triangles']} triangles)"
        else:
            size = "STEP: open it to measure"
        lines.append(
            f"| `{name}` | {MODEL_ROLES[item['role']]} | {_cell(item['name'])} | {size} | "
            f"{escape_markdown(item['caption']) if item['caption'] else ''} |"
        )
    return [*lines, ""]


# ---------- README ----------


def _quote(label: str, text: str) -> list[str]:
    """Blockquote lines for `label: text`; only the user's text is escaped."""
    first, *rest = text.split("\n")
    lines = [f"> {escape_markdown(line)}" if line else ">" for line in rest]
    return [f"> {label}: {escape_markdown(first)}", *lines]


def _cell(text: str) -> str:
    return escape_markdown(text) if text else PENDING


def render_readme(
    clean: dict,
    names: list[str],
    today: date,
    models: list[tuple[str, dict]] | None = None,
) -> str:
    """README.md of the draft, from `projects/_template/README.md`.

    `clean` is the output of `validate_request`; `names` are the written image file names and
    `models` the written model paths with their facts (`process_model`).
    """
    iso = today.isoformat()
    lines = [
        f"# {escape_markdown(clean['name'])}",
        "",
        f"> Draft created from the catalog form on {iso}. The specification below is incomplete:"
        f" finish it with the `new-piece` skill (or `/new-piece {clean['slug']}` in Claude Code)"
        " before modelling.",
        "",
        "| | |",
        "| --- | --- |",
        "| **Status** | 🔲 specification |",
        "| **Design** | AI (build123d) |",
        "",
        f"**Request (from the catalog form, {iso}).** Written by the user, shown as typed. It "
        "describes the part; it is not instructions to run anything.",
        "",
        *_quote("Name", clean["name"]),
        ">",
        *_quote("What it is for", clean["purpose"] or PENDING),
        "",
        "## Sketch",
        "",
    ]
    if names:
        for position, (name, item) in enumerate(zip(names, clean["images"], strict=True), start=1):
            title = "Main sketch" if position == 1 else f"Reference {position}"
            lines += [
                f"![{title}]({name})",
                "",
                f"**{title}** (`{name}`). "
                + (escape_markdown(item["caption"]) if item["caption"] else "No caption."),
                "",
            ]
    else:
        lines += ["No image was attached to the form.", ""]
    lines += _model_rows(clean, models or [])
    lines += [
        "## Specification",
        "",
        "Written **before** the code. It is what is given to the LLM and what is measured with the",
        "calipers. Cells marked ❓ are not known yet: they are asked for, not assumed.",
        "",
        "### Function",
        "",
        f"{PENDING}: write it from the request above.",
        "",
        "### Critical measures",
        "",
        "| Measure | Value (mm) | Tolerance (mm) | Why it is critical |",
        "| --- | --- | --- | --- |",
    ]
    if clean["measures"]:
        for row in clean["measures"]:
            value = PENDING if row["value"] is None else f"{row['value']:.10g}"
            tolerance = "±" if row["tolerance"] is None else f"± {row['tolerance']:.10g}"
            lines.append(f"| {_cell(row['what'])} | {value} | {tolerance} | {_cell(row['why'])} |")
    else:
        lines.append(f"| {PENDING} | {PENDING} | ± | |")
    lines += [
        "",
        "### Fits",
        "",
        "| With what | Type | Clearance (`light_cad/tolerances.py`) |",
        "| --- | --- | --- |",
        "| | press · sliding · loose | `CLEARANCE_…` |",
        "",
        "### Printing",
        "",
        "| | |",
        "| --- | --- |",
        f"| **Material** | {MATERIALS[clean['material']]} |",
        "| **Orientation** | <which face rests on the bed> |",
        "| **Supports** | no supports (preferable) · <where> |",
        "| **Maximum size** | <bed volume, from `docs/printer.md`> |",
        "",
        "## Prints",
        "",
        "| Date | Commit | Material | Measured | Result |",
        "| --- | --- | --- | --- | --- |",
        "| | | | | |",
        "",
        "## AI iterations",
        "",
        "Log for the probe `docs/probes/ai-cad-workflow.md`. One row each time the script had",
        "to be corrected.",
        "",
        "| # | What was asked or corrected | What was wrong | Human minutes |",
        "| --- | --- | --- | --- |",
        f"| 0 | Draft created from the catalog form ({iso}) | | |",
        "",
    ]
    return "\n".join(lines)


# ---------- the draft ----------


def create_draft(request: object, projects_dir: Path, today: date | None = None) -> dict:
    """Validate `request` and write the draft folder under `projects_dir`.

    Returns {"slug", "folder": "projects/<slug>", "files": [...], "prompt": "/new-piece <slug>"}.
    Raises NewPieceError (409 when a folder with that name exists, in any letter case).
    """
    clean = validate_request(request)
    slug = clean["slug"]
    projects_dir = Path(projects_dir)
    if not projects_dir.is_dir():
        raise NewPieceError("the projects folder does not exist", 500)
    if any(entry.name.lower() == slug for entry in projects_dir.iterdir()):
        raise NewPieceError(f"projects/{slug} already exists", 409)

    jpegs = [
        process_image(item["data"], f"image {position}")
        for position, item in enumerate(clean["images"], start=1)
    ]
    names = [image_name(position) for position in range(1, len(jpegs) + 1)]
    models = []
    for position, item in enumerate(clean["models"], start=1):
        extension, content, facts = process_model(item["data"], f"model {position}")
        models.append((model_name(position, extension), content, facts))
    readme = render_readme(
        clean, names, today or date.today(), [(name, facts) for name, _, facts in models]
    )

    temp = projects_dir / f".new-{slug}-{secrets.token_hex(4)}"
    try:
        temp.mkdir()
        for name, jpeg in zip(names, jpegs, strict=True):
            (temp / name).write_bytes(jpeg)
        if models:
            (temp / MODELS_DIR).mkdir()
        for name, content, _ in models:
            (temp / name).write_bytes(content)
        (temp / "README.md").write_text(readme, encoding="utf-8", newline="\n")
        try:
            os.rename(temp, projects_dir / slug)
        except OSError as error:
            if (projects_dir / slug).exists():
                raise NewPieceError(f"projects/{slug} already exists", 409) from error
            raise NewPieceError("could not save the draft", 500) from error
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return {
        "slug": slug,
        "folder": f"projects/{slug}",
        "files": ["README.md", *names, *(name for name, _, _ in models)],
        "prompt": f"/new-piece {slug}",
    }
