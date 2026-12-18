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


# The threaded coupon takes ~10x longer to build than any other part, so only its
# build check is in the slow tier (its measures are in test_calibration_thread.py).
SCRIPT_PARAMS = [
    pytest.param(
        path,
        marks=pytest.mark.slow if path.parent.name == "calibration-thread" else (),
        id=f"{path.parent.name}/{path.name}",
    )
    for path in SCRIPTS
]


@pytest.mark.parametrize("script", SCRIPT_PARAMS)
def test_build_returns_valid_solid(script, built):
    part = built(script.parent.name, script.name)
    assert part.is_valid
    assert part.volume > 0
