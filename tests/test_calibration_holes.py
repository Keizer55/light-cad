"""Medidas críticas de projects/calibration-holes/: diámetros nominales, largos y separación."""

import pytest

pytest.importorskip("build123d")

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
BED = 256.0  # mm, de docs/printer.md


@pytest.fixture(scope="module")
def holes():
    return load_module("calibration-holes")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-holes")


def test_is_one_valid_solid(part):
    assert part.is_valid
    assert len(part.solids()) == 1


def test_nine_diameters_from_2_to_10(holes):
    assert holes.DIAMETERS == pytest.approx((2, 3, 4, 5, 6, 7, 8, 9, 10))


def test_vertical_holes_are_through_and_at_their_nominal(holes, part):
    for x, diameter in zip(holes.CENTRES, holes.DIAMETERS, strict=True):
        hole = measure.hole_at(part, (x, holes.VERTICAL_Y, 0), Z)
        assert hole.diameter == pytest.approx(diameter, abs=0.001)
        assert hole.length == pytest.approx(holes.BASE_THICKNESS)
    assert len(measure.holes(part, Z)) == len(holes.DIAMETERS)


def test_horizontal_holes_are_through_and_at_their_nominal(holes, part):
    for x, diameter in zip(holes.CENTRES, holes.DIAMETERS, strict=True):
        hole = measure.hole_at(part, (x, holes.HORIZONTAL_Y, holes.HORIZONTAL_Z), Y)
        assert hole.diameter == pytest.approx(diameter, abs=0.001)
        assert hole.length == pytest.approx(holes.WALL_THICKNESS)
    assert len(measure.holes(part, Y)) == len(holes.DIAMETERS)


def test_there_are_no_other_holes(part):
    assert measure.holes(part, X) == []


def test_modelled_at_nominal_without_oversize(holes):
    # La galga mide cuánto cierra la impresora un agujero: el modelo no compensa nada.
    assert holes.DIAMETERS[0] == holes.FIRST_DIAMETER


def test_plate_wall_and_material_between_holes(holes, part):
    middle = (holes.CENTRES[0] + holes.CENTRES[1]) / 2
    plate = measure.thickness(part, (middle, holes.VERTICAL_Y, 1), Z)
    wall = measure.thickness(part, (middle, holes.HORIZONTAL_Y, holes.HORIZONTAL_Z), Y)
    between = measure.thickness(part, (middle, holes.VERTICAL_Y, holes.BASE_THICKNESS / 2), X)
    assert plate == pytest.approx(holes.BASE_THICKNESS)
    assert wall == pytest.approx(holes.WALL_THICKNESS)
    assert between == pytest.approx(holes.HOLE_GAP)


def test_every_hole_keeps_material_around_it(holes):
    # Entre la parte alta del agujero horizontal más grande y lo alto del muro queda margen.
    top = holes.HORIZONTAL_Z + holes.LAST_DIAMETER / 2
    assert holes.WALL_TOP - top == pytest.approx(holes.WALL_TOP_MARGIN)
    assert holes.WALL_TOP_MARGIN >= 1.2  # MIN_WALL


def test_fits_the_bed_and_has_the_labels_on_top(holes, part):
    length, depth, height = measure.size(part)
    assert max(length, depth) < BED
    assert height == pytest.approx(holes.WALL_TOP + holes.LABEL_HEIGHT)
