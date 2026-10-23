"""Utilidades de common/: tolerancias y exportación."""

import pytest

from common import tolerances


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
    from common.export import export_all

    paths = export_all(build123d.Box(10, 10, 10), str(tmp_path / "part.py"), "cube")

    assert [p.name for p in paths] == ["cube.step", "cube.stl"]
    assert all(p.parent == tmp_path / "exports" and p.stat().st_size > 0 for p in paths)
