"""Medidas críticas de projects/calibration-walls/: grosor de cada pared y cada nervio."""

import pytest

pytest.importorskip("build123d")

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Z = (1, 0, 0), (0, 0, 1)
BED = 256.0  # mm, de docs/printer.md
EXPECTED = (0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)


@pytest.fixture(scope="module")
def walls():
    return load_module("calibration-walls")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-walls")


def test_is_one_valid_solid(part):
    assert part.is_valid
    assert len(part.solids()) == 1


def test_nine_thicknesses_from_04_to_2(walls):
    assert walls.THICKNESSES == pytest.approx(EXPECTED)


def test_every_wall_has_its_thickness(walls, part):
    for i, expected in enumerate(EXPECTED):
        point = (walls.column_x(i), walls.WALL_Y, walls.BASE_THICKNESS + walls.WALL_HEIGHT / 2)
        assert measure.thickness(part, point, X) == pytest.approx(expected, abs=0.001)


def test_every_rib_has_its_thickness(walls, part):
    for i, expected in enumerate(EXPECTED):
        point = (walls.column_x(i), walls.RIB_Y, walls.BASE_THICKNESS + walls.RIB_HEIGHT / 2)
        assert measure.thickness(part, point, X) == pytest.approx(expected, abs=0.001)


def test_heights_and_base(walls, part):
    for y, height in ((walls.WALL_Y, walls.WALL_HEIGHT), (walls.RIB_Y, walls.RIB_HEIGHT)):
        total = measure.thickness(part, (walls.column_x(3), y, walls.BASE_THICKNESS / 2), Z)
        assert total - walls.BASE_THICKNESS == pytest.approx(height)
    base = measure.thickness(part, (1, 1, walls.BASE_THICKNESS / 2), Z)
    assert base == pytest.approx(walls.BASE_THICKNESS)


def test_neighbouring_columns_do_not_touch(walls):
    # Al menos MIN_WALL de aire entre la pared más gruesa y la columna vecina.
    assert walls.PITCH - walls.LAST_THICKNESS >= 1.2


def test_fits_the_bed_and_labels_stand_as_high_as_ribs(walls, part):
    length, depth, height = measure.size(part)
    assert max(length, depth) < BED
    assert height == pytest.approx(walls.BASE_THICKNESS + walls.WALL_HEIGHT)
    assert walls.LABEL_HEIGHT == walls.RIB_HEIGHT
