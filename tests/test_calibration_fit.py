"""Medidas críticas de projects/calibration-fit/: los diámetros modelados de cada agujero."""

import pytest

pytest.importorskip("build123d")

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

Z = (0, 0, 1)


@pytest.fixture(scope="module")
def fit():
    return load_module("calibration-fit")


@pytest.fixture(scope="module")
def plate(built):
    return built("calibration-fit")


def test_is_one_valid_solid(plate):
    assert plate.is_valid
    assert len(plate.solids()) == 1


def test_there_is_one_hole_per_diameter_from_1_to_2(fit):
    assert fit.DIAMETERS[0] == pytest.approx(1.0)
    assert fit.DIAMETERS[-1] == pytest.approx(2.0)
    assert len(fit.DIAMETERS) == 11


def test_every_hole_is_through_and_modelled_at_its_diameter(fit, plate):
    for i, diameter in enumerate(fit.DIAMETERS):
        hole = measure.hole_at(plate, (fit.hole_x(i), 0, 0), Z)
        assert hole.diameter == pytest.approx(diameter, abs=0.001)
        assert hole.length == pytest.approx(fit.THICKNESS)


def test_plate_size(fit, plate):
    assert measure.size(plate) == pytest.approx((fit.LENGTH, fit.WIDTH, fit.THICKNESS))
