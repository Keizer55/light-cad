"""Helpers de exportación a STEP, STL y glTF."""

import copy
import math
import tempfile
from datetime import datetime
from pathlib import Path

from build123d import Compound, Location, Matrix, Shape, Unit, export_gltf, export_step, export_stl

from light_cad.identity import build_identity
from light_cad.parts import Assembly, RequestError, load_module, part_blocks, validate_request

# Precisión de la malla STL (mm y radianes). Valores más pequeños dan
# curvas más suaves a cambio de archivos más grandes.
STL_TOLERANCE = 0.01  # mm, desviación lineal máxima de la malla
STL_ANGULAR_TOLERANCE = 0.1  # rad, desviación angular máxima de la malla

# Misma malla que el STL (decisión 2026-10-23): el GLB es para mirar en el
# navegador, no para fabricar, así que basta con igualar lo ya decidido.
GLB_TOLERANCE = 0.01  # mm, desviación lineal máxima de la malla
GLB_ANGULAR_TOLERANCE = 0.1  # rad, desviación angular máxima de la malla


def exports_dir(script_file: str) -> Path:
    """Carpeta exports/ junto al script indicado (normalmente __file__)."""
    folder = Path(script_file).resolve().parent / "exports"
    folder.mkdir(exist_ok=True)
    return folder


def _maybe_snapshot_export(script_file: str) -> None:
    """Record a local snapshot when exporting a part under projects/<piece>/."""
    script_path = Path(script_file).resolve()
    projects_dir = Path(__file__).resolve().parents[1] / "projects"
    if (
        script_path.is_file()
        and script_path.parent.parent == projects_dir
        and not script_path.parent.name.startswith(("_", "."))
    ):
        from light_cad.versions import record_snapshot

        result = record_snapshot(script_path.parent.name, source="export")
        if result["created"]:
            print(f"Snapshot saved: {result['id']}")


def export_all(shape: Shape, script_file: str, name: str) -> list[Path]:
    """Exporta `shape` a exports/<name>.step y exports/<name>.stl.

    Devuelve las rutas de los archivos generados.
    """
    paths = export_to(shape, exports_dir(script_file), name)
    _maybe_snapshot_export(script_file)
    return paths


def export_to(shape: Shape, folder: Path, name: str) -> list[Path]:
    """Exporta `shape` a <folder>/<name>.step y <folder>/<name>.stl (el catálogo usa su carpeta)."""
    folder.mkdir(parents=True, exist_ok=True)
    step_path = folder / f"{name}.step"
    stl_path = folder / f"{name}.stl"

    if not export_step(shape, step_path):
        raise RuntimeError(f"No se pudo exportar {step_path}")
    if not export_stl(
        shape,
        stl_path,
        tolerance=STL_TOLERANCE,
        angular_tolerance=STL_ANGULAR_TOLERANCE,
    ):
        raise RuntimeError(f"No se pudo exportar {stl_path}")

    for path in (step_path, stl_path):
        print(f"Exportado: {path}")
    return [step_path, stl_path]


def bake_location(shape: Shape) -> Shape:
    """Hornea la localización de `shape` en su geometría (raíz en identidad).

    Hace falta para glTF: OCP escribe la traslación de la localización de CAD sin
    rotarla al marco glTF (Y arriba), pero la especificación aplica T*R, así que un
    lector por especificación (three.js) la traslada tras la rotación Z-up→Y-up y el
    desplazamiento sale horizontal en vez de vertical. Medido el 2026-10-26 con la
    lámpara: `middle` quedaba en z +38 en vez de y +38. `transform_shape` no sirve:
    compone la matriz con la localización en vez de hornearla.
    """
    location = shape.location
    if location.wrapped.IsIdentity():
        return shape
    transform = Matrix(location.wrapped.Transformation())
    return shape.transform_geometry(transform).located(Location())


def export_glb(shape: Shape, path: Path) -> Path:
    """Exporta `shape` a `path` como glTF binario (.glb), para el catálogo web.

    La localización se hornea (véase `bake_location`). El color no se hornea aquí:
    el catálogo pinta cada bloque con los `VIEW_COLORS`/`VIEW_ALPHAS` de la pieza
    desde su manifiesto.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = export_gltf(
        bake_location(shape),
        path,
        binary=True,
        linear_deflection=GLB_TOLERANCE,
        angular_deflection=GLB_ANGULAR_TOLERANCE,
    )
    if not ok:
        raise RuntimeError(f"No se pudo exportar {path}")
    print(f"Exportado: {path}")
    return path


# --- Export to bytes, for library consumers (server, MCP) -------------------
#
# The file exporters above write where the caller points them. A server wants
# the bytes and the metadata to answer an HTTP request, without inventing a
# path, cleaning it up, or guessing the media type. `export_part` is that:
# same targets as `inspect_part`, one format, validated options, bytes back.


#: Formats `export_part` can produce, with their media types. 3MF is a plate
#: (bed layout, several files when it does not fit), not a part export, so it
#: stays with `light_cad.plate` / `scripts/plate.py`.
EXPORT_FORMATS = {
    "stl": "model/stl",
    "step": "model/step",
    "glb": "model/gltf-binary",
}

_UNITS = {"mm": Unit.MM, "cm": Unit.CM, "m": Unit.M, "in": Unit.IN}

# STEP headers carry a timestamp; pinning it by default makes the same build
# export byte-identical STEP (STL and GLB already are). Pass `timestamp=` to
# stamp a real time instead.
_STEP_TIMESTAMP = "1970-01-01T00:00:00"


def export_part(
    target,
    format: str,
    params: dict | None = None,
    *,
    projects_dir: Path | None = None,
    ascii_format: bool = False,
    tolerance: float | None = None,
    angular_tolerance: float | None = None,
    unit: str = "mm",
    timestamp: str | datetime | None = None,
    block: str | None = None,
) -> dict:
    """Export a part to bytes in one format, with the metadata to serve it.

    `target` is as in `inspect_part`: a shape, an `Assembly`, a
    `{name: shape}` dict, or a piece id with validated `params` overrides.
    A piece is exported as modelled (`assembly()` blocks in assembly
    position, else `build()`), not arranged on a print plate. Several blocks
    become one labelled compound: STEP and GLB keep the block names as
    product/node names, STL merges them into one mesh (the format has no
    names). Nothing is written to the caller's filesystem: exporters that
    need a path get a temporary directory that is removed afterwards, also
    on error.

    `block` names one block to export on its own, where it sits in the
    assembly (`blocks` then lists only it); an unknown name raises
    `RequestError`. The build identity stays that of the whole piece.

    Options are validated per format and never silently ignored — an option
    that does not apply raises `RequestError`, as do an unknown format, unit
    or value:

    - `ascii_format` (STL only): ASCII instead of binary STL.
    - `tolerance` / `angular_tolerance` (STL and GLB): mesh linear (mm) and
      angular (rad) deflection; defaults are the `STL_*` / `GLB_*` constants.
    - `unit` (STEP and GLB): the unit the shape's coordinates are in —
      "mm" (default), "cm", "m" or "in" — converted on export. STL has no
      units and is always millimetres.
    - `timestamp` (STEP only): header timestamp, ISO string or `datetime`.
      The default pins it to 1970-01-01 so the same build exports
      byte-identical STEP, as STL and GLB already do.

    Returns a dict: `format`, `media_type`, `filename`, `size_bytes`,
    `piece` (id or None), `params` (applied overrides), `blocks` (names),
    `options` (as resolved), `identity` / `fingerprint` (build identity for
    a piece id, else None — the cache key the bytes belong to) and `data`
    (the bytes themselves, so the dict is not JSON-serialisable as a whole).
    """
    fmt = _check_format(format)
    options = _check_options(
        fmt,
        ascii_format=ascii_format,
        tolerance=tolerance,
        angular_tolerance=angular_tolerance,
        unit=unit,
        timestamp=timestamp,
    )
    piece, applied, blocks = _resolve_blocks(target, params, projects_dir)
    if block is not None:
        if not isinstance(block, str) or block not in blocks:
            raise RequestError(f"unknown block {block!r}: use one of {', '.join(blocks)}")
        blocks = {block: blocks[block]}
    shape = _compound(blocks)
    data = _export_bytes(shape, fmt, options)
    identity = (
        build_identity(piece, applied, projects_dir=projects_dir) if piece is not None else None
    )
    return {
        "format": fmt,
        "media_type": EXPORT_FORMATS[fmt],
        "filename": f"{piece or 'part'}.{fmt}",
        "size_bytes": len(data),
        "piece": piece,
        "params": applied,
        "blocks": list(blocks),
        "options": options,
        "identity": identity,
        "fingerprint": identity["fingerprint"] if identity else None,
        "data": data,
    }


def export_bytes(target, format: str, params: dict | None = None, **options) -> bytes:
    """Just the bytes of `export_part` (same target, format and options)."""
    return export_part(target, format, params, **options)["data"]


def _check_format(format: object) -> str:
    if not isinstance(format, str):
        raise RequestError(f"format must be a string, not {type(format).__name__}")
    fmt = format.strip().lower().lstrip(".")
    if fmt == "stp":
        fmt = "step"
    if fmt not in EXPORT_FORMATS:
        raise RequestError(
            f"unknown export format {format!r}: use one of {', '.join(sorted(EXPORT_FORMATS))}"
        )
    return fmt


def _check_options(fmt, *, ascii_format, tolerance, angular_tolerance, unit, timestamp) -> dict:
    def refuse(option, applies):
        raise RequestError(f"{option} does not apply to {fmt} export (only {applies})")

    if not isinstance(ascii_format, bool):
        raise RequestError("ascii_format must be true or false")
    if ascii_format and fmt != "stl":
        refuse("ascii_format", "stl")
    for name, value in (("tolerance", tolerance), ("angular_tolerance", angular_tolerance)):
        if value is None:
            continue
        if fmt == "step":
            refuse(name, "stl and glb")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RequestError(f"{name} must be a number")
        if not math.isfinite(value) or value <= 0:
            raise RequestError(f"{name} must be positive and finite, not {value!r}")
    if not isinstance(unit, str) or unit.lower() not in _UNITS:
        raise RequestError(f"unknown unit {unit!r}: use one of {', '.join(sorted(_UNITS))}")
    unit = unit.lower()
    if unit != "mm" and fmt == "stl":
        refuse("unit", "step and glb; stl is always millimetres")
    if timestamp is not None:
        if fmt != "step":
            refuse("timestamp", "step")
        if isinstance(timestamp, datetime):
            timestamp = timestamp.isoformat(timespec="seconds")
        elif isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp).isoformat(timespec="seconds")
            except ValueError:
                raise RequestError(f"timestamp is not an ISO datetime: {timestamp!r}") from None
        else:
            raise RequestError("timestamp must be an ISO string or a datetime")

    mesh = fmt in ("stl", "glb")
    return {
        "ascii_format": ascii_format if fmt == "stl" else None,
        "tolerance": (
            float(tolerance)
            if tolerance is not None
            else (STL_TOLERANCE if fmt == "stl" else GLB_TOLERANCE)
            if mesh
            else None
        ),
        "angular_tolerance": (
            float(angular_tolerance)
            if angular_tolerance is not None
            else (STL_ANGULAR_TOLERANCE if fmt == "stl" else GLB_ANGULAR_TOLERANCE)
            if mesh
            else None
        ),
        "unit": unit if fmt != "stl" else None,
        "timestamp": (timestamp or _STEP_TIMESTAMP) if fmt == "step" else None,
    }


def _resolve_blocks(target, params, projects_dir) -> tuple[str | None, dict, dict]:
    """(piece id, applied params, blocks) for any accepted `target`, as modelled."""
    if isinstance(target, str):
        piece, applied = validate_request(target, params or {}, projects_dir=projects_dir)
        module = load_module(piece, overrides=applied or None, projects_dir=projects_dir)
        blocks, _colors, _alphas = part_blocks(module)
        return piece, applied, blocks
    if params:
        raise ValueError("params only apply when target is a piece id")
    if isinstance(target, Assembly):
        return None, {}, dict(target.shapes)
    if isinstance(target, dict):
        return None, {}, dict(target)
    if isinstance(target, Shape):
        return None, {}, {"part": target}
    raise TypeError(
        "target must be a shape, an Assembly, a {name: shape} dict or a piece id, "
        f"not {type(target).__name__}"
    )


def _compound(blocks: dict) -> Shape:
    if not blocks:
        raise RequestError("no blocks to export")
    labelled = []
    for name, shape in blocks.items():
        if not isinstance(shape, Shape):
            raise TypeError(f"block {name!r} is not a shape: {type(shape).__name__}")
        if not shape.solids():
            raise RequestError(f"block {name!r} has no solids to export")
        # Deep copy: labelling must not mutate the caller's shape, and OCCT caches
        # the first tessellation on a shape — a copy re-meshes at the requested
        # tolerance instead of silently reusing an earlier export's mesh.
        block = copy.deepcopy(shape)
        block.label = name
        labelled.append(block)
    if len(labelled) == 1:
        return labelled[0]
    return Compound(children=labelled)


def _export_bytes(shape: Shape, fmt: str, options: dict) -> bytes:
    with tempfile.TemporaryDirectory(prefix="light-cad-export-") as folder:
        path = Path(folder) / f"part.{fmt}"
        if fmt == "stl":
            ok = export_stl(
                shape,
                path,
                tolerance=options["tolerance"],
                angular_tolerance=options["angular_tolerance"],
                ascii_format=options["ascii_format"],
            )
        elif fmt == "step":
            ok = export_step(
                shape, path, unit=_UNITS[options["unit"]], timestamp=options["timestamp"]
            )
        else:  # glb: bake locations, as export_glb does (see bake_location)
            ok = export_gltf(
                bake_location(shape),
                path,
                binary=True,
                unit=_UNITS[options["unit"]],
                linear_deflection=options["tolerance"],
                angular_deflection=options["angular_tolerance"],
            )
        if not ok or not path.is_file():
            raise RuntimeError(f"could not export {fmt}")
        return path.read_bytes()
