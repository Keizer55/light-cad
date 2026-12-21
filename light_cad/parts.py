"""Carga de las piezas de projects/ para los scripts de scripts/."""

import ast
import functools
import importlib.util
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from build123d import Shape

from light_cad.projects import is_project_dir, is_variant_dir, read_piece_meta, read_variant

# Raíz del repo. Los scripts la añaden al sys.path antes de importar light_cad/.
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Assembly:
    """Los bloques de una pieza de varias partes, cada uno en su posición de montaje."""

    shapes: dict[str, Shape]
    colors: dict[str, str] = field(default_factory=dict)  # opcional, por bloque
    alphas: dict[str, float] = field(default_factory=dict)  # opcional, 1 = opaco


def _build_scripts(folder: Path) -> list[Path]:
    """The scripts of `folder` that define build(), sorted."""
    return sorted(
        path for path in folder.glob("*.py") if "def build(" in path.read_text(encoding="utf-8")
    )


def _projects_root(projects_dir: Path | None) -> Path:
    """The folder that holds the pieces: `projects_dir`, or `ROOT / "projects"` (read per call).

    Raises FileNotFoundError, naming the folder and `projects_dir`, when it does not exist.
    """
    root = Path(projects_dir) if projects_dir is not None else ROOT / "projects"
    if not root.is_dir():
        raise FileNotFoundError(
            f"projects folder not found: {root} (pass projects_dir= with the folder that holds "
            "your parts, one subfolder per part)"
        )
    return root


def piece_ids(*, projects_dir: Path | None = None) -> list[str]:
    """The pieces of projects/ (or of `projects_dir`), sorted.

    A piece is either:
    - a top-level folder with at least one script that defines `build()`, or
    - a child folder (`<project>/<part>`) inside a project container (`project.json`,
      no top-level `build()`) holding either `variant.json` or a `build()` script.

    Folders starting with an underscore or a dot (the template, a draft being written) and
    drafts without a script (a README and images, see `light_cad/newpiece.py`) are not pieces.
    A folder with two scripts with build() is listed: `_script_path` fails loudly on it.
    """
    ids: list[str] = []
    for entry in _projects_root(projects_dir).iterdir():
        if not entry.is_dir() or entry.is_symlink() or entry.name.startswith(("_", ".")):
            continue
        if _build_scripts(entry):
            ids.append(entry.name)
        elif is_project_dir(entry):
            for child in entry.iterdir():
                if not child.is_dir() or child.is_symlink() or child.name.startswith(("_", ".")):
                    continue
                if is_variant_dir(child) or _build_scripts(child):
                    ids.append(f"{entry.name}/{child.name}")
    return sorted(ids)


def _resolve_piece(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> tuple[Path, dict | None]:
    """Return `(script_path, variant_dict_or_None)` for standalone, project, or variant IDs."""
    root = _projects_root(projects_dir)
    variant = read_variant(piece, projects_dir=root)
    if variant is not None:
        template = variant["template"]
        if "/" in template or template.startswith(("_", ".")):
            raise SystemExit(f"Invalid template {template!r} referenced by {piece}")
        folder = root / template
    else:
        folder = root / piece
    candidates = [folder / script] if script else _build_scripts(folder)
    if len(candidates) != 1 or not candidates[0].is_file():
        found = ", ".join(path.name for path in candidates) or "ninguno"
        raise SystemExit(f"Se esperaba un script con build() en {folder} (encontrados: {found})")
    return candidates[0], variant


def _script_path(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> Path:
    path, _ = _resolve_piece(piece, script, projects_dir=projects_dir)
    return path


def load_module(
    piece: str,
    script: str | None = None,
    overrides: dict[str, object] | None = None,
    *,
    projects_dir: Path | None = None,
) -> ModuleType:
    """Importa el script de projects/<piece>/ (o la plantilla de su variant.json).

    `overrides` ({PARAMETER: value}) rebuilds the module with other values for some design
    parameters (see `discover_params`). For variants (`variant.json`), saved parameters are
    applied first and `overrides` layer on top. The script file is never touched: its syntax
    tree is read, the literal of each overridden constant is replaced, and that tree is
    compiled and run so derived constants recompute cleanly.
    """
    path, variant = _resolve_piece(piece, script, projects_dir=projects_dir)
    name = f"lc_{piece}_{path.stem}".replace("/", "_").replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    merged: dict[str, object] = {}
    if variant is not None:
        merged.update(variant.get("parameters") or {})
    if overrides:
        merged.update(overrides)
    if not merged:
        spec.loader.exec_module(module)
        return module

    source = path.read_text(encoding="utf-8")
    known = {param.name: param for param in _params_from_source(source)}
    unknown = sorted(set(merged) - set(known))
    if unknown:
        raise ValueError(f"not a design parameter of {piece}: {', '.join(unknown)}")
    tree = ast.parse(source, filename=str(path))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in merged
        ):
            param = known[node.targets[0].id]
            value = merged[param.name]
            if param.kind == "boolean":
                if not isinstance(value, bool):
                    raise ValueError(f"{param.name} must be true or false")
            elif param.kind == "string":
                if not isinstance(value, str):
                    raise ValueError(f"{param.name} must be a string")
            elif isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{param.name} must be a number")
            else:
                value = int(value) if param.integer else float(value)
            node.value = ast.copy_location(ast.Constant(value=value), node.value)
    exec(compile(tree, str(path), "exec"), module.__dict__)  # our own script, not request data
    return module


@dataclass(frozen=True)
class Param:
    """A design parameter: an uppercase constant at the top of a part script.

    Numeric constants are always parameters. Boolean and string constants become
    parameters only when the script declares them in its optional `PARAMS` dict, so
    existing constants such as `NAME = "..."` keep their old meaning.

    A part may declare a real schema instead of relying on the heuristic bounds
    (default / 10 to default * 10), either in the parameter's comment::

        CLEARANCE = 0.2  # mm, fit clearance [0.05..0.5; step 0.05; group fit]
        SLOTS = 5  # slots per face [1..12]
        STEP = 0.05  # mm, clearance step [choices: 0.025, 0.05, 0.1]

    or in a literal `PARAMS` dict in the script, which overrides the comment
    key by key and is the only way to declare boolean/string parameters::

        PARAMS = {
            "CLEARANCE": {"min": 0.05, "max": 0.5, "step": 0.05, "group": "fit"},
            "ROUNDED": {"type": "boolean"},
            "MATERIAL": {"type": "string", "choices": ["PLA", "PETG"]},
        }

    `minimum_source` / `maximum_source` say whether each bound was "declared" by
    the part or is the "heuristic" fallback, so consumers know which to trust.
    """

    name: str
    default: float | int | bool | str
    unit: str  # "mm" when the comment starts with "mm,", "" when it gives no unit
    description: str
    integer: bool
    kind: str = ""  # "number" | "integer" | "boolean" | "string"; derived when empty
    declared_minimum: float | None = None
    declared_maximum: float | None = None
    step: float | None = None
    choices: tuple | None = None
    group: str = ""
    schema_declared: bool = False  # the part declared any schema for this parameter

    def __post_init__(self):
        if not self.kind:
            if isinstance(self.default, bool):
                kind = "boolean"
            elif isinstance(self.default, str):
                kind = "string"
            elif self.integer:
                kind = "integer"
            else:
                kind = "number"
            object.__setattr__(self, "kind", kind)

    @property
    def minimum(self) -> float | None:
        """Smallest accepted value: the declared minimum, else a tenth of the default."""
        if self.declared_minimum is not None:
            return self.declared_minimum
        if self.kind not in ("number", "integer"):
            return None
        return _bound(self.default, low=True, integer=self.integer)

    @property
    def maximum(self) -> float | None:
        """Largest accepted value: the declared maximum, else ten times the default."""
        if self.declared_maximum is not None:
            return self.declared_maximum
        if self.kind not in ("number", "integer"):
            return None
        return _bound(self.default, low=False, integer=self.integer)

    @property
    def minimum_source(self) -> str | None:
        if self.declared_minimum is not None:
            return "declared"
        return "heuristic" if self.minimum is not None else None

    @property
    def maximum_source(self) -> str | None:
        if self.declared_maximum is not None:
            return "declared"
        return "heuristic" if self.maximum is not None else None

    @property
    def bounds_declared(self) -> bool:
        """True when both bounds come from the part, not the heuristic."""
        return self.declared_minimum is not None and self.declared_maximum is not None

    def to_dict(self) -> dict:
        """The parameter schema as plain JSON-serialisable data, for server/catalog use."""
        return {
            "name": self.name,
            "default": self.default,
            "unit": self.unit,
            "description": self.description,
            "integer": self.integer,
            "type": self.kind,
            "min": self.minimum,
            "max": self.maximum,
            "min_source": self.minimum_source,
            "max_source": self.maximum_source,
            "bounds_declared": self.bounds_declared,
            "schema_declared": self.schema_declared,
            "step": self.step,
            "choices": list(self.choices) if self.choices is not None else None,
            "group": self.group,
        }


def _bound(default: float, low: bool, integer: bool) -> float:
    if default == 0:
        value = 0.0 if low else 10.0
    elif default > 0:
        value = default / 10 if low else default * 10
    else:
        value = default * 10 if low else default / 10
    if integer:
        return float(math.ceil(value) if low else math.floor(value))
    return round(value, 6)


def _literal_number(node: ast.expr) -> int | float | None:
    """The number written in `node` if it is a plain numeric literal (optionally signed)."""
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        sign = -1 if isinstance(node.op, ast.USub) else 1
        node = node.operand
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    ):
        return sign * node.value
    return None


def _literal_value(node: ast.expr) -> int | float | bool | str | None:
    """The literal in `node` if it is a number, boolean or string constant."""
    number = _literal_number(node)
    if number is not None:
        return number
    if isinstance(node, ast.Constant) and isinstance(node.value, (bool, str)):
        return node.value
    return None


_SCHEMA_KEYS = {"min", "minimum", "max", "maximum", "step", "choices", "type", "group", "unit",
                "description"}
_TYPE_ALIASES = {"float": "number", "int": "integer", "bool": "boolean", "str": "string"}
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_COMMENT_SCHEMA = re.compile(r"\[([^\[\]]*)\]\s*$")
_SCHEMA_START = re.compile(
    rf"^(?:{_NUMBER}\s*\.\.|step\b|choices\b|group\b|min\b|max\b)", re.IGNORECASE
)


def _comment_schema(comment: str, name: str) -> tuple[str, dict]:
    """Split a trailing `[schema]` bracket off a parameter comment.

    Returns (comment without the bracket, declared schema). A bracket that does
    not start like a schema is ordinary description text and is left alone; one
    that starts like a schema but is malformed is an author error.
    """
    match = _COMMENT_SCHEMA.search(comment)
    if not match or not _SCHEMA_START.match(match.group(1).strip()):
        return comment, {}
    schema: dict = {}
    for clause in match.group(1).split(";"):
        clause = clause.strip()
        if not clause:
            continue
        range_match = re.fullmatch(rf"({_NUMBER})\s*\.\.\s*({_NUMBER})", clause)
        step_match = re.fullmatch(rf"step\s+({_NUMBER})", clause, re.IGNORECASE)
        bound_match = re.fullmatch(rf"(min|max)\s+({_NUMBER})", clause, re.IGNORECASE)
        group_match = re.fullmatch(r"group\s+([\w-]+)", clause, re.IGNORECASE)
        if range_match:
            schema["min"], schema["max"] = (float(range_match.group(i)) for i in (1, 2))
        elif step_match:
            schema["step"] = float(step_match.group(1))
        elif bound_match:
            schema[bound_match.group(1).lower()] = float(bound_match.group(2))
        elif group_match:
            schema["group"] = group_match.group(1)
        elif clause.lower().startswith("choices"):
            rest = clause[len("choices"):].strip().lstrip(":").strip()
            try:
                schema["choices"] = ast.literal_eval(f"[{rest}]")
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"{name}: bad choices in comment schema: {clause!r}") from error
        else:
            raise ValueError(f"{name}: unknown comment schema clause: {clause!r}")
    return comment[: match.start()].rstrip(), schema


def _declared_schemas(tree: ast.Module) -> dict[str, dict]:
    """The script's optional literal `PARAMS = {NAME: {schema}}` dict, read, not run."""
    for node in tree.body:
        if not (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "PARAMS"
        ):
            continue
        try:
            declared = ast.literal_eval(node.value)
        except (SyntaxError, ValueError) as error:
            raise ValueError("PARAMS must be a literal dict of parameter schemas") from error
        if not isinstance(declared, dict) or not all(
            isinstance(key, str) and isinstance(value, dict) for key, value in declared.items()
        ):
            raise ValueError("PARAMS must be a dict of {parameter name: schema dict}")
        return declared
    return {}


def _make_param(name: str, value, unit: str, description: str, schema: dict) -> Param:
    """Build a Param from a literal default plus its declared schema, checking both."""
    unknown = sorted(set(schema) - _SCHEMA_KEYS)
    if unknown:
        raise ValueError(f"{name}: unknown schema keys: {', '.join(unknown)}")
    if isinstance(value, bool):
        kind = "boolean"
    elif isinstance(value, str):
        kind = "string"
    elif isinstance(value, int):
        kind = "integer"
    else:
        kind = "number"
    declared_type = schema.get("type")
    if declared_type is not None:
        if not isinstance(declared_type, str):
            raise ValueError(f"{name}: schema type must be a string")
        declared_type = _TYPE_ALIASES.get(declared_type, declared_type)
        if declared_type == "number" and kind == "integer":
            kind = "number"  # an int default may be declared as a plain number
        elif declared_type != kind:
            raise ValueError(
                f"{name}: declared type {declared_type!r} does not match its default {value!r}"
            )
    numeric = kind in ("number", "integer")

    def _number(key: str) -> float | None:
        raw = schema.get(key)
        if raw is None:
            return None
        if not numeric:
            raise ValueError(f"{name}: {key} only applies to numeric parameters")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
            raise ValueError(f"{name}: schema {key} must be a finite number")
        return int(raw) if kind == "integer" and float(raw) == int(raw) else float(raw)

    declared_minimum = _number("min") if "min" in schema else _number("minimum")
    declared_maximum = _number("max") if "max" in schema else _number("maximum")
    step = _number("step")
    if step is not None and step <= 0:
        raise ValueError(f"{name}: schema step must be positive")
    if (
        declared_minimum is not None
        and declared_maximum is not None
        and declared_minimum > declared_maximum
    ):
        raise ValueError(
            f"{name}: schema min {declared_minimum:g} is above max {declared_maximum:g}"
        )
    if numeric:
        if declared_minimum is not None and value < declared_minimum:
            raise ValueError(
                f"{name}: default {value:g} is below its declared min {declared_minimum:g}"
            )
        if declared_maximum is not None and value > declared_maximum:
            raise ValueError(
                f"{name}: default {value:g} is above its declared max {declared_maximum:g}"
            )
        if step is not None:
            base = declared_minimum if declared_minimum is not None else 0
            if abs(round((value - base) / step) * step + base - value) > 1e-9:
                raise ValueError(
                    f"{name}: default {value:g} is not on its step grid "
                    f"(step {step:g} from {base:g})"
                )
    choices = schema.get("choices")
    if choices is not None:
        if not isinstance(choices, (list, tuple)) or not choices:
            raise ValueError(f"{name}: schema choices must be a non-empty list")
        normalised = []
        for choice in choices:
            if kind == "boolean" and not isinstance(choice, bool):
                raise ValueError(f"{name}: choices must be true/false values")
            if kind == "string" and not isinstance(choice, str):
                raise ValueError(f"{name}: choices must be strings")
            if numeric and (isinstance(choice, bool) or not isinstance(choice, (int, float))):
                raise ValueError(f"{name}: choices must be numbers")
            normalised.append(
                int(choice) if kind == "integer" else float(choice) if numeric else choice
            )
        choices = tuple(normalised)
        if value not in choices:
            raise ValueError(
                f"{name}: default {value!r} is not one of its choices {list(choices)!r}"
            )
    group = schema.get("group", "")
    if not isinstance(group, str):
        raise ValueError(f"{name}: schema group must be a string")
    return Param(
        name=name,
        default=value,
        unit=str(schema.get("unit", unit)),
        description=str(schema.get("description", description)),
        integer=kind == "integer",
        kind=kind,
        declared_minimum=declared_minimum,
        declared_maximum=declared_maximum,
        step=step,
        choices=choices,
        group=group,
        schema_declared=bool(schema),
    )


def _params_from_source(source: str) -> list[Param]:
    lines = source.splitlines()
    tree = ast.parse(source)
    declared = _declared_schemas(tree)
    constants: list[tuple[str, object, str, str, dict]] = []
    for node in tree.body:
        if not (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            continue
        name = node.targets[0].id
        value = _literal_value(node.value)
        if value is None or not name.isupper() or name.startswith("_") or name == "PARAMS":
            continue
        # Numeric constants are parameters as before; boolean/string constants
        # only when PARAMS declares them (NAME = "..." stays a plain constant).
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            if name not in declared:
                continue
        tail = lines[node.end_lineno - 1][node.end_col_offset :]
        comment = tail.split("#", 1)[1].strip() if "#" in tail else ""
        comment, comment_schema = _comment_schema(comment, name)
        unit, _, description = comment.partition(",")
        if not description or " " in unit.strip() or len(unit.strip()) > 8:
            unit, description = "", comment  # the comment is not shaped "unit, what it is"
        constants.append((name, value, unit.strip(), description.strip(), comment_schema))
    unknown = sorted(set(declared) - {name for name, *_ in constants})
    if unknown:
        raise ValueError(
            f"PARAMS declares parameters that are not literal constants: {', '.join(unknown)}"
        )
    return [
        _make_param(name, value, unit, description, {**comment_schema, **declared.get(name, {})})
        for name, value, unit, description, comment_schema in constants
    ]


def discover_params(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> list[Param]:
    """Design parameters of a piece, read from its script without running it.

    A parameter is a module-level `NAME = <number>` with an uppercase name; its comment, if
    any, gives the unit and description (`# mm, what it is`) and may declare a schema
    (`# mm, what it is [0.05..0.5; step 0.05]`). A literal `PARAMS` dict in the script may
    declare/override schema per parameter and is how boolean/string parameters opt in
    (see `Param`). Constants computed from other constants are derived values, not
    parameters, and are left out.
    """
    path = _script_path(piece, script, projects_dir=projects_dir)
    return _params_from_source(path.read_text(encoding="utf-8"))


def param_schema(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> list[dict]:
    """`discover_params` as plain JSON-serialisable dicts (`Param.to_dict`), for consumers."""
    return [param.to_dict() for param in discover_params(piece, script, projects_dir=projects_dir)]


class RequestError(ValueError):
    """A regeneration request that must be refused; `status` is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def validate_request(
    piece: object,
    values: object,
    *,
    projects_dir: Path | None = None,
    allow_locked: bool = False,
) -> tuple[str, dict[str, object]]:
    """Check a regeneration request and return (piece, {parameter: value}).

    The piece must be one of `piece_ids()` (the request string is only compared against that
    list, never used as a path) and every key one of its discovered parameters. Values must
    match the parameter's type (real JSON numbers for numeric parameters — no strings,
    booleans, NaN or infinity — whole numbers for integer parameters, true/false for
    boolean parameters, strings for string parameters) and satisfy its declared schema:
    bounds (declared, or the heuristic fallback), step grid and choices. A value off the
    step grid is refused, not snapped: silently changing a requested dimension would build
    a different part than the one asked for.

    For variants (`variant.json`), values are compared against the variant's saved parameter
    value (falling back to the script default) so resetting a value back to the template
    default is preserved. When `locked` is true and `allow_locked` is false, any parameter
    differing from the saved baseline raises `RequestError(..., 409)`.
    """
    if not isinstance(piece, str):
        raise RequestError("piece must be a string")
    matches = [known for known in piece_ids(projects_dir=projects_dir) if known == piece]
    if not matches:
        raise RequestError("unknown piece", 404)
    piece = matches[0]
    if not isinstance(values, dict):
        raise RequestError("params must be an object")
    known = {param.name: param for param in discover_params(piece, projects_dir=projects_dir)}
    meta = read_piece_meta(piece, projects_dir=projects_dir)
    saved_params = meta.get("parameters") or {}
    is_locked = bool(meta.get("locked", False))
    clean: dict[str, object] = {}
    for key, value in values.items():
        param = known.get(key)
        if param is None:
            raise RequestError(f"unknown parameter: {key}")
        if param.kind == "boolean":
            if not isinstance(value, bool):  # 0/1 are not booleans here
                raise RequestError(f"{key} must be true or false")
        elif param.kind == "string":
            if not isinstance(value, str):
                raise RequestError(f"{key} must be a string")
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise RequestError(f"{key} must be a number")
            try:
                finite = math.isfinite(value)
            except OverflowError:  # a JSON integer too large for a float
                finite = False
            if not finite:
                raise RequestError(f"{key} must be finite")
            if param.integer:
                if float(value) != int(value):
                    raise RequestError(f"{key} must be a whole number")
                value = int(value)
            else:
                value = float(value)
            if not param.minimum <= value <= param.maximum:
                raise RequestError(
                    f"{key} must be between {param.minimum:g} and {param.maximum:g}", 422
                )
            if param.step is not None:
                base = param.declared_minimum if param.declared_minimum is not None else 0
                if abs(round((value - base) / param.step) * param.step + base - value) > 1e-9:
                    raise RequestError(
                        f"{key} must be on the step grid (step {param.step:g} from {base:g})",
                        422,
                    )
        if param.choices is not None and value not in param.choices:
            allowed = ", ".join(repr(choice) for choice in param.choices)
            raise RequestError(f"{key} must be one of: {allowed}", 422)
        baseline = saved_params.get(key, param.default)
        if value != baseline:
            if is_locked and not allow_locked:
                raise RequestError(
                    f"Part {piece!r} is locked (Fixed). Unlock or duplicate it before changing parameters.",
                    409,
                )
            clean[key] = value
    return piece, clean


def load_part(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> Shape:
    """Construye la pieza de projects/<piece>/ llamando al build() de su script."""
    return load_module(piece, script, projects_dir=projects_dir).build()


def cache_builders(module: ModuleType) -> ModuleType:
    """Cache zero-argument `blocks`, `assembly`, and `build` calls on a freshly loaded module.

    One-shot pipelines (`build_catalog`, `regenerate`) query `part_blocks`, `build`,
    `print_shapes`, and `spec.dimensions` on the same module; caching avoids rebuilding the
    same OCCT solids three or four times per piece.
    """
    for name in ("blocks", "assembly", "build"):
        fn = getattr(module, name, None)
        if not callable(fn):
            continue

        def _wrap(orig):
            sentinel = object()
            cached = sentinel

            @functools.wraps(orig)
            def wrapper(*args, **kwargs):
                nonlocal cached
                if args or kwargs:
                    return orig(*args, **kwargs)
                if cached is sentinel:
                    cached = orig()
                return dict(cached) if isinstance(cached, dict) else cached

            return wrapper

        setattr(module, name, _wrap(fn))
    return module


def part_blocks(module: ModuleType) -> tuple[dict[str, Shape], dict[str, str], dict[str, float]]:
    """The blocks of a loaded piece with their view colours and alphas.

    Pieces without `assembly()` give a single block called "part".
    """
    if hasattr(module, "assembly"):
        return (
            module.assembly(),
            getattr(module, "VIEW_COLORS", {}),
            getattr(module, "VIEW_ALPHAS", {}),
        )
    return {"part": module.build()}, {}, {}


def load_assembly(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> Assembly | None:
    """Los bloques de la pieza por separado, o None si su script no define `assembly()`.

    `assembly()` devuelve {nombre: sólido} con cada bloque en su posición de montaje. El script
    puede definir además `VIEW_COLORS` y `VIEW_ALPHAS` ({nombre: valor}) para el visor.
    """
    module = load_module(piece, script, projects_dir=projects_dir)
    if not hasattr(module, "assembly"):
        return None
    return Assembly(
        shapes=module.assembly(),
        colors=getattr(module, "VIEW_COLORS", {}),
        alphas=getattr(module, "VIEW_ALPHAS", {}),
    )
