"""scripts/model_views.py: 4 PNG views of an STL or STEP reference model, all in tmp_path."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from light_cad.refmodel import binary_stl
from scripts.render import SIZE

ROOT = Path(__file__).resolve().parents[1]
VIEW_NAMES = ["iso", "front", "top", "side"]


def _load():
    path = ROOT / "scripts" / "model_views.py"
    spec = importlib.util.spec_from_file_location("lc_model_views", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _box_triangles(sx=20.0, sy=10.0, sz=5.0):
    v = np.array([[x, y, z] for x in (0, sx) for y in (0, sy) for z in (0, sz)], dtype=float)
    quads = [
        (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
        (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3),
    ]
    tris = []
    for a, b, c, d in quads:
        tris.append([v[a], v[b], v[c]])
        tris.append([v[a], v[c], v[d]])
    return np.array(tris)


def _assert_pngs(out):
    for name in VIEW_NAMES:
        image = Image.open(out / f"{name}.png")
        assert image.size == (SIZE, SIZE)
        assert np.asarray(image.convert("L")).min() < 250, f"{name} is blank"


def test_stl_box_writes_four_views(tmp_path, capsys):
    stl = tmp_path / "box.stl"
    stl.write_bytes(binary_stl(_box_triangles()))
    out = tmp_path / "out"
    assert _load().main([str(stl), "--out", str(out)]) == 0
    _assert_pngs(out)
    assert "20.0 x 10.0 x 5.0" in capsys.readouterr().out


def test_step_box_writes_four_views(tmp_path):
    pytest.importorskip("build123d")
    from build123d import Box, export_step

    step = tmp_path / "box.step"
    export_step(Box(20, 10, 5), str(step))
    out = tmp_path / "out"
    assert _load().main([str(step), "--out", str(out)]) == 0
    _assert_pngs(out)


def test_text_file_exits_with_2(tmp_path):
    text = tmp_path / "notes.txt"
    text.write_text("hello")
    assert _load().main([str(text), "--out", str(tmp_path / "out")]) == 2


def test_broken_stl_exits_with_2(tmp_path):
    stl = tmp_path / "bad.stl"
    stl.write_bytes(b"not a mesh")
    assert _load().main([str(stl), "--out", str(tmp_path / "out")]) == 2
