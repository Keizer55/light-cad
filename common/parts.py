"""Carga de las piezas de projects/ para los scripts de scripts/."""

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from build123d import Shape

# Raíz del repo. Los scripts la añaden al sys.path antes de importar common/.
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Assembly:
    """Los bloques de una pieza de varias partes, cada uno en su posición de montaje."""

    shapes: dict[str, Shape]
    colors: dict[str, str] = field(default_factory=dict)  # opcional, por bloque
    alphas: dict[str, float] = field(default_factory=dict)  # opcional, 1 = opaco


def load_module(piece: str, script: str | None = None) -> ModuleType:
    """Importa el script de projects/<piece>/ que define build()."""
    folder = ROOT / "projects" / piece
    if script:
        candidates = [folder / script]
    else:
        candidates = sorted(
            path for path in folder.glob("*.py") if "def build(" in path.read_text(encoding="utf-8")
        )
    if len(candidates) != 1 or not candidates[0].is_file():
        found = ", ".join(path.name for path in candidates) or "ninguno"
        raise SystemExit(f"Se esperaba un script con build() en {folder} (encontrados: {found})")

    path = candidates[0]
    name = f"lc_{piece}_{path.stem}".replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_part(piece: str, script: str | None = None) -> Shape:
    """Construye la pieza de projects/<piece>/ llamando al build() de su script."""
    return load_module(piece, script).build()


def load_assembly(piece: str, script: str | None = None) -> Assembly | None:
    """Los bloques de la pieza por separado, o None si su script no define `assembly()`.

    `assembly()` devuelve {nombre: sólido} con cada bloque en su posición de montaje. El script
    puede definir además `VIEW_COLORS` y `VIEW_ALPHAS` ({nombre: valor}) para el visor.
    """
    module = load_module(piece, script)
    if not hasattr(module, "assembly"):
        return None
    return Assembly(
        shapes=module.assembly(),
        colors=getattr(module, "VIEW_COLORS", {}),
        alphas=getattr(module, "VIEW_ALPHAS", {}),
    )
