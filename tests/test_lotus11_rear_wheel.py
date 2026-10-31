"""Medidas críticas de projects/lotus11-rear-wheel/: gargantas de la junta N19 y agujero del eje."""

import math

import pytest

pytest.importorskip("build123d")

from common import measure  # noqa: E402
from common.parts import load_module  # noqa: E402

Z = (0, 0, 1)


@pytest.fixture(scope="module")
def wheel_module():
    return load_module("lotus11-rear-wheel")


@pytest.fixture(scope="module")
def wheel(wheel_module):
    return wheel_module.build()


def radial(angle):
    return (math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0)


def test_is_one_valid_solid(wheel):
    assert wheel.is_valid
    assert len(wheel.solids()) == 1


def test_overall_size_is_ridge_diameter_by_width(wheel_module, wheel):
    assert measure.size(wheel) == pytest.approx(
        (wheel_module.RIDGE_DIAMETER, wheel_module.RIDGE_DIAMETER, wheel_module.WIDTH), abs=0.01
    )
    assert wheel_module.RIDGE_DIAMETER == pytest.approx(28.8)
    assert wheel_module.WIDTH == pytest.approx(15.5)


def test_groove_bottom_is_the_ring_inner_diameter(wheel_module, wheel):
    """Ø24,6 en las tres gargantas: el material llega a ese radio y no más."""
    for zc in wheel_module.GROOVE_CENTERS:
        (start, end) = measure.spans(wheel, (0, 0, zc), (1, 0, 0))[-1]
        assert end == pytest.approx(12.3, abs=0.01)
    assert wheel_module.RING_ID == pytest.approx(24.6)


def test_groove_opening_leaves_the_ring_squeezed_by_the_readme_amount(wheel_module, wheel):
    """Entre los flancos de los rebordes, la garganta central mide 3,6 - 2 x 0,2 = 3,2."""
    x = wheel_module.GROOVE_LIP_R + 0.4
    middle = wheel_module.WIDTH / 2
    assert measure.gap(wheel, (x, 0, middle), Z) == pytest.approx(3.2, abs=0.01)


def test_the_three_grooves_are_evenly_spaced_and_centred(wheel_module):
    low, mid, high = wheel_module.GROOVE_CENTERS
    assert mid == pytest.approx(wheel_module.WIDTH / 2)
    assert mid - low == pytest.approx(high - mid)


def test_axle_hole_lobes_grip_the_axle(wheel_module, wheel):
    """Cada lóbulo queda a Ø1,3 modelado (impreso ~1,2); entre lóbulos, el alivio de Ø2,0."""
    z = (wheel_module.BORE_TOP_Z + wheel_module.BORE_BOTTOM_Z) / 2
    for i in range(wheel_module.LOBE_COUNT):
        angle = wheel_module.LOBE_FIRST_ANGLE + i * 360 / wheel_module.LOBE_COUNT
        start, _ = measure.spans(wheel, (0, 0, z), radial(angle))[-1]
        assert start == pytest.approx(0.65, abs=0.001)
        gap_angle = angle + 60
        start, _ = measure.spans(wheel, (0, 0, z), radial(gap_angle))[-1]
        assert start == pytest.approx(1.0, abs=0.001)
    assert wheel_module.LOBE_DIAMETER < wheel_module.AXLE_DIAMETER


def test_axle_hole_is_four_millimetres_long(wheel_module, wheel):
    point = (0, 0.8, (wheel_module.BORE_TOP_Z + wheel_module.BORE_BOTTOM_Z) / 2)
    assert measure.thickness(wheel, point, Z) == pytest.approx(4.02, abs=0.01)
