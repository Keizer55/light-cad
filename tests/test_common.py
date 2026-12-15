"""Utilidades de light_cad/: tolerancias, exportación y caché de constructores."""

import types

import pytest

from light_cad import parts, tolerances


def test_hole_diameter_adds_oversize():
    assert tolerances.hole_diameter(8.0) == pytest.approx(8.0 + tolerances.HOLE_OVERSIZE)
    assert tolerances.hole_diameter(8.0, oversize=0.0) == pytest.approx(8.0)


def test_clearances_are_ordered():
    assert 0 < tolerances.CLEARANCE_PRESS < tolerances.CLEARANCE_SLIDE < tolerances.CLEARANCE_LOOSE


def test_screw_holes_include_oversize_and_grow_with_size():
    holes = list(tolerances.SCREW_CLEARANCE_HOLE.values())
    assert holes == sorted(holes)
    assert tolerances.SCREW_CLEARANCE_HOLE["M3"] > 3.0 + tolerances.HOLE_OVERSIZE


def test_export_all_writes_step_and_stl(tmp_path):
    build123d = pytest.importorskip("build123d")
    from light_cad.export import export_all

    paths = export_all(build123d.Box(10, 10, 10), str(tmp_path / "part.py"), "cube")

    assert [p.name for p in paths] == ["cube.step", "cube.stl"]
    assert all(p.parent == tmp_path / "exports" and p.stat().st_size > 0 for p in paths)


def test_cache_builders_runs_once_and_protects_dict():
    calls = {"blocks": 0, "build": 0}

    def make_blocks():
        calls["blocks"] += 1
        return {"a": 1}

    def make_build(scale=1):
        calls["build"] += 1
        return 10 * scale

    module = types.SimpleNamespace(blocks=make_blocks, build=make_build)
    parts.cache_builders(module)

    first = module.blocks()
    first["a"] = 99
    assert module.blocks() == {"a": 1}
    assert calls["blocks"] == 1

    assert module.build() == 10
    assert module.build() == 10
    assert calls["build"] == 1

    assert module.build(2) == 20
    assert calls["build"] == 2
