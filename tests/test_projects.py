"""Cada script de projects/ construye un sólido válido, sin exportar nada."""

from pathlib import Path

import pytest

pytest.importorskip("build123d")

from common import measure  # noqa: E402
from common.parts import load_module  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(
    path
    for path in (ROOT / "projects").glob("*/*.py")
    if "def build(" in path.read_text(encoding="utf-8")
)


def load_script(path: Path):
    """Importa un script de pieza por ruta (las carpetas usan guiones, no son paquetes)."""
    return load_module(path.parent.name, path.name)


def test_there_are_scripts():
    assert SCRIPTS, "no se encontró ningún script con build() en projects/"


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_build_returns_valid_solid(script):
    part = load_script(script).build()
    assert part.is_valid
    assert part.volume > 0


def test_example_box_dimensions():
    """Las medidas críticas del README de example-box: caja, agujero pasante y chaflán."""
    box = load_script(ROOT / "projects" / "example-box" / "box.py")
    part = box.build()
    assert measure.size(part) == pytest.approx((box.LENGTH, box.WIDTH, box.HEIGHT))
    hole = measure.hole_at(part, (0, 0, 0), (0, 0, 1))
    assert hole.diameter == pytest.approx(box.hole_diameter(box.HOLE_NOMINAL))
    assert hole.length == pytest.approx(box.HEIGHT)  # pasante
    # El chaflán recorta cada arista exterior: la pared junto al agujero mide lo previsto.
    assert measure.thickness(part, (box.LENGTH / 4, 0, 0), (1, 0, 0)) == pytest.approx(
        box.LENGTH / 2 - hole.radius
    )
