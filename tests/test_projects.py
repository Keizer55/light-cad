"""Cada script de projects/ construye un sólido válido, sin exportar nada."""

from pathlib import Path

import pytest

pytest.importorskip("build123d")

from light_cad.parts import load_module  # noqa: E402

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
def test_build_returns_valid_solid(script, built):
    part = built(script.parent.name, script.name)
    assert part.is_valid
    assert part.volume > 0
