"""Carga de las piezas de projects/ para los scripts de scripts/."""

import ast
import functools
import importlib.util
import math
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from build123d import Shape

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

    A piece is a folder with at least one script that defines build().

    Folders starting with an underscore or a dot (the template, a draft being written) and
    drafts without a script (a README and images, see `light_cad/newpiece.py`) are not pieces.
    A folder with two scripts with build() is listed: `_script_path` fails loudly on it.
    """
    return sorted(
        entry.name
        for entry in _projects_root(projects_dir).iterdir()
        if entry.is_dir() and not entry.name.startswith(("_", ".")) and _build_scripts(entry)
    )


def _script_path(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> Path:
    folder = _projects_root(projects_dir) / piece
    candidates = [folder / script] if script else _build_scripts(folder)
    if len(candidates) != 1 or not candidates[0].is_file():
        found = ", ".join(path.name for path in candidates) or "ninguno"
        raise SystemExit(f"Se esperaba un script con build() en {folder} (encontrados: {found})")
    return candidates[0]


def load_module(
    piece: str,
    script: str | None = None,
    overrides: dict[str, float] | None = None,
    *,
    projects_dir: Path | None = None,
) -> ModuleType:
    """Importa el script de projects/<piece>/ que define build().

    `overrides` ({PARAMETER: number}) rebuilds the module with other values for some design
    parameters (see `discover_params`). The script file is never touched: its syntax tree is
    read, the literal of each overridden constant is replaced by the given number, and that tree
    is compiled and run, so derived constants are computed from the new values. Without
    `overrides` the script loads exactly as before.
    """
    path = _script_path(piece, script, projects_dir=projects_dir)
    name = f"lc_{piece}_{path.stem}".replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    if not overrides:
        spec.loader.exec_module(module)
        return module

    source = path.read_text(encoding="utf-8")
    known = {param.name: param for param in _params_from_source(source)}
    unknown = sorted(set(overrides) - set(known))
    if unknown:
        raise ValueError(f"not a design parameter of {piece}: {', '.join(unknown)}")
    tree = ast.parse(source, filename=str(path))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in overrides
        ):
            param = known[node.targets[0].id]
            number = overrides[param.name]
            number = int(number) if param.integer else float(number)
            node.value = ast.copy_location(ast.Constant(value=number), node.value)
    exec(compile(tree, str(path), "exec"), module.__dict__)  # our own script, not request data
    return module


@dataclass(frozen=True)
class Param:
    """A design parameter: an uppercase numeric constant at the top of a part script."""

    name: str
    default: float
    unit: str  # "mm" when the comment starts with "mm,", "" when it gives no unit
    description: str
    integer: bool

    @property
    def minimum(self) -> float:
        """Smallest accepted value: a tenth of the default (0 when the default is 0)."""
        return _bound(self.default, low=True, integer=self.integer)

    @property
    def maximum(self) -> float:
        """Largest accepted value: ten times the default (10 when the default is 0)."""
        return _bound(self.default, low=False, integer=self.integer)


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


def _params_from_source(source: str) -> list[Param]:
    lines = source.splitlines()
    params = []
    for node in ast.parse(source).body:
        if not (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            continue
        name = node.targets[0].id
        value = _literal_number(node.value)
        if value is None or not name.isupper() or name.startswith("_"):
            continue
        tail = lines[node.end_lineno - 1][node.end_col_offset :]
        comment = tail.split("#", 1)[1].strip() if "#" in tail else ""
        unit, _, description = comment.partition(",")
        if not description or " " in unit.strip() or len(unit.strip()) > 8:
            unit, description = "", comment  # the comment is not shaped "unit, what it is"
        params.append(
            Param(
                name=name,
                default=value,
                unit=unit.strip(),
                description=description.strip(),
                integer=isinstance(value, int),
            )
        )
    return params


def discover_params(
    piece: str, script: str | None = None, *, projects_dir: Path | None = None
) -> list[Param]:
    """Design parameters of a piece, read from its script without running it.

    A parameter is a module-level `NAME = <number>` with an uppercase name; its comment, if
    any, gives the unit and description (`# mm, what it is`). Constants computed from other
    constants are derived values, not parameters, and are left out.
    """
    path = _script_path(piece, script, projects_dir=projects_dir)
    return _params_from_source(path.read_text(encoding="utf-8"))


class RequestError(ValueError):
    """A regeneration request that must be refused; `status` is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def validate_request(
    piece: object, values: object, *, projects_dir: Path | None = None
) -> tuple[str, dict[str, float]]:
    """Check a regeneration request and return (piece, {parameter: number}).

    The piece must be one of `piece_ids()` (the request string is only compared against that
    list, never used as a path) and every key one of its discovered parameters. Values must be
    real JSON numbers (no strings, booleans, NaN or infinity), whole numbers for integer
    parameters, and inside the parameter's bounds. Values equal to the default are dropped.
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
    clean: dict[str, float] = {}
    for key, value in values.items():
        param = known.get(key)
        if param is None:
            raise RequestError("unknown parameter")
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
        if value != param.default:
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
