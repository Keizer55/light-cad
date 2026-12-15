"""light_cad/measure.py: medidas exactas de un sólido sobre piezas de geometría conocida."""

import pytest

pytest.importorskip("build123d")

from build123d import Box, Compound, Cylinder, Pos, Rotation  # noqa: E402

from light_cad import measure  # noqa: E402

Z = (0, 0, 1)
X = (1, 0, 0)
Y = (0, 1, 0)


@pytest.fixture(scope="module")
def plate():
    """Placa de 40 × 30 × 6 con un agujero pasante de Ø8 en el centro y otro de Ø4 tumbado."""
    part = Box(40, 30, 6)
    part -= Cylinder(radius=4, height=10)
    part -= Pos(12, 0, 0) * Rotation(90, 0, 0) * Cylinder(radius=2, height=40)
    return part


@pytest.fixture(scope="module")
def lid_on_box():
    """Caja abierta de pared 2 (z de 0 a 20) y una tapa que entra con 0,3 de holgura por lado."""
    box = Pos(0, 0, 10) * Box(30, 30, 20) - Pos(0, 0, 12) * Box(26, 26, 20)
    lid = Pos(0, 0, 16) * Box(26 - 0.6, 26 - 0.6, 8)  # z de 12 a 20, enrasada con el borde
    return Compound([box, lid])


def test_size_is_the_bounding_box(plate):
    assert measure.size(plate) == pytest.approx((40, 30, 6))


def test_spans_list_material_along_a_line(plate):
    # De lado a lado por el centro, por encima del agujero tumbado: material, agujero, material.
    assert measure.spans(plate, (0, 0, 2.5), X) == pytest.approx([(-20, -4), (4, 20)])
    # A la altura del agujero tumbado, la recta lo cruza también.
    assert measure.spans(plate, (0, 0, 0), X) == pytest.approx([(-20, -4), (4, 10), (14, 20)])
    # Desde fuera y a lo largo de Z en una esquina maciza: un solo tramo.
    assert measure.spans(plate, (15, 10, -50), Z) == pytest.approx([(47, 53)])
    assert measure.spans(plate, (100, 100, 0), Z) == []


def test_thickness_measures_the_material_the_point_is_in(plate):
    assert measure.thickness(plate, (15, 10, 0), Z) == pytest.approx(6)
    assert measure.thickness(plate, (15, 10, 2.5), X) == pytest.approx(40)
    # Entre el agujero central y el borde.
    assert measure.thickness(plate, (-10, 0, 0), X) == pytest.approx(20 - 4)
    # A la altura del agujero tumbado, solo queda el material entre él y el borde.
    assert measure.thickness(plate, (15, 10, 0), X) == pytest.approx(20 - 14)


def test_thickness_fails_outside_the_material(plate):
    with pytest.raises(ValueError, match="no hay material"):
        measure.thickness(plate, (0, 0, 0), Z)  # dentro del agujero


def test_gap_measures_the_clearance_between_two_bodies(lid_on_box):
    # A media altura de la tapa, de pared a tapa.
    z = 20 - 1
    assert measure.gap(lid_on_box, (13 - 0.15, 0, z), X) == pytest.approx(0.3)
    assert measure.gap(lid_on_box, (0, -13 + 0.15, z), Y) == pytest.approx(0.3)
    # El agujero de la placa también es un hueco entre material.


def test_gap_fails_inside_material_or_without_material_on_both_sides(lid_on_box, plate):
    with pytest.raises(ValueError, match="no está en un hueco"):
        measure.gap(lid_on_box, (14, 0, 10), X)  # dentro de la pared
    with pytest.raises(ValueError, match="no está en un hueco"):
        measure.gap(plate, (0, 0, 0), Z)  # el agujero está abierto por arriba y por abajo


def test_holes_find_concave_cylinders_only(plate):
    found = measure.holes(plate)
    assert sorted(hole.diameter for hole in found) == pytest.approx([4, 8])
    vertical = measure.holes(plate, Z)
    assert len(vertical) == 1
    assert vertical[0].diameter == pytest.approx(8)
    assert vertical[0].length == pytest.approx(6)
    assert tuple(vertical[0].center) == pytest.approx((0, 0, 0))


def test_holes_count_a_split_cylinder_once_and_ignore_bosses():
    tube = Cylinder(radius=10, height=5) - Cylinder(radius=8, height=6)
    found = measure.holes(tube)
    assert [hole.diameter for hole in found] == pytest.approx([16])
    # Un pivote macizo no tiene agujeros, aunque tenga una cara cilíndrica.
    assert measure.holes(Cylinder(radius=3, height=10)) == []
    # Un agujero cortado en dos caras por otra operación sigue siendo uno.
    split = Box(20, 20, 10) - Cylinder(radius=3, height=20) - Box(1, 30, 30)
    assert len(measure.holes(split, Z)) == 1


def test_hole_at_picks_the_hole_through_a_point(plate):
    hole = measure.hole_at(plate, (0, 0, 3), Z)
    assert hole.diameter == pytest.approx(8)
    side = measure.hole_at(plate, (12, 10, 0), Y)
    assert side.diameter == pytest.approx(4)
    assert side.length == pytest.approx(30)


def test_hole_at_fails_when_there_is_no_hole_there(plate):
    with pytest.raises(ValueError, match="no hay agujero"):
        measure.hole_at(plate, (15, 10, 0), Z)
    with pytest.raises(ValueError, match="no hay agujero"):
        measure.hole_at(plate, (0, 0, 0), X)  # el de Ø8 es vertical


def test_measures_work_on_a_compound(lid_on_box):
    assert measure.size(lid_on_box) == pytest.approx((30, 30, 20))
    assert measure.thickness(lid_on_box, (14, 0, 10), X) == pytest.approx(2)
