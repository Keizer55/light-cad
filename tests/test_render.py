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


def test_render_a_piece(tmp_path, built):
    render = load_render()
    paths = render.render(built("calibration-fit"), tmp_path / "renders")

    assert [p.name for p in paths] == ["iso.png", "front.png", "top.png", "side.png"]
    for path in paths:
        with Image.open(path) as image:
            assert image.size == (render.SIZE, render.SIZE)
            # Hay dibujo: algún píxel oscuro sobre el fondo blanco.
            assert image.convert("L").getextrema()[0] < 50


def test_load_part_rejects_unknown_piece():
    with pytest.raises(SystemExit):
        load_render().load_part("does-not-exist")


def test_render_dimensioned_draws_overall_and_spec_dimensions(tmp_path, built):
    from light_cad.parts import load_module

    render = load_render()
    module = load_module("lamp-truncated-triangle")
    shape = built("lamp-truncated-triangle")
    dims = render.dimensions_from_spec("lamp-truncated-triangle", module, shape)
    paths = render.render_dimensioned(
        shape,
        tmp_path / "dim",
        dimensions=dims,
        title="Truncated-triangle lamp",
        subtitle="3 piezas: bottom, middle, top",
    )

    assert [p.name for p in paths] == ["iso.png", "front.png", "top.png", "side.png"]
    for path in paths:
        with Image.open(path) as image:
            assert image.size == (render.DIM_SIZE, render.DIM_SIZE)

    with Image.open(tmp_path / "dim" / "front.png") as front:
        pixels = list(front.convert("RGB").get_flattened_data())
        assert any(r < 80 and b > 180 for r, _g, b in pixels), "faltan cotas generales azules"
        assert any(r > 150 and g < 60 and b < 90 for r, g, b in pixels), "faltan cotas críticas"
        assert any(r < 50 and g < 50 and b < 50 for r, g, b in pixels), "faltan aristas del modelo"


def test_render_cli_dimensioned_and_blocks(monkeypatch, tmp_path):
    render = load_render()
    out = tmp_path / "out"
    monkeypatch.setattr(
        "sys.argv",
        [
            "render.py",
            "lamp-truncated-triangle",
            "--dimensioned",
            "--blocks",
            "--out",
            str(out),
        ],
    )
    render.main()

    assert not (out / "front.png").exists()
    assert (out / "dimensioned" / "front.png").is_file()
    for block in ("bottom", "plate", "middle", "top"):
        assert (out / "blocks" / block / "front.png").is_file()
