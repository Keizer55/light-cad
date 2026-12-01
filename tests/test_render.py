"""scripts/render.py deja 4 PNG legibles, sin escribir en artifacts/."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("build123d")
Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]


def load_render():
    spec = importlib.util.spec_from_file_location("lc_render", ROOT / "scripts" / "render.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_render_a_piece(tmp_path):
    render = load_render()
    paths = render.render(render.load_part("calibration-fit"), tmp_path / "renders")

    assert [p.name for p in paths] == ["iso.png", "front.png", "top.png", "side.png"]
    for path in paths:
        with Image.open(path) as image:
            assert image.size == (render.SIZE, render.SIZE)
            # Hay dibujo: algún píxel oscuro sobre el fondo blanco.
            assert image.convert("L").getextrema()[0] < 50


def test_load_part_rejects_unknown_piece():
    with pytest.raises(SystemExit):
        load_render().load_part("does-not-exist")
