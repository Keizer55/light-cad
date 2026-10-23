"""Cada script de projects/ construye un sólido válido, sin exportar nada."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("build123d")

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(
    path
    for path in (ROOT / "projects").glob("*/*.py")
    if "def build(" in path.read_text(encoding="utf-8")
)


def load_script(path: Path):
    """Importa un script de pieza por ruta (las carpetas usan guiones, no son paquetes)."""
    name = f"lc_{path.parent.name}_{path.stem}".replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_there_are_scripts():
    assert SCRIPTS, "no se encontró ningún script con build() en projects/"


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_build_returns_valid_solid(script):
    part = load_script(script).build()
    assert part.is_valid
    assert part.volume > 0


def test_example_box_dimensions():
    box = load_script(ROOT / "projects" / "example-box" / "box.py")
    size = box.build().bounding_box().size
    assert (size.X, size.Y, size.Z) == pytest.approx((box.LENGTH, box.WIDTH, box.HEIGHT))
