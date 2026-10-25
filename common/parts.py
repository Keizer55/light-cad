"""Carga de las piezas de projects/ para los scripts de scripts/."""

import importlib.util
from pathlib import Path

from build123d import Shape

# Raíz del repo. Los scripts la añaden al sys.path antes de importar common/.
ROOT = Path(__file__).resolve().parents[1]


def load_part(piece: str, script: str | None = None) -> Shape:
    """Construye la pieza de projects/<piece>/ llamando al build() de su script."""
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
    return module.build()
