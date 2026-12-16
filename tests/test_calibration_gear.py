"""Critical measures of projects/calibration-gear/: pins, bores, centre distance and backlash."""

import math

import pytest

pytest.importorskip("build123d")
pytest.importorskip("py_gearworks")

from build123d import Pos, Rot  # noqa: E402

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Z = (1, 0, 0), (0, 0, 1)
EXPECTED = (0.10, 0.20, 0.30)


@pytest.fixture(scope="module")
def gear():
    return load_module("calibration-gear")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-gear")


def volume(shape) -> float:
    return 0.0 if shape is None else sum(abs(s.volume) for s in shape.solids())


def test_is_valid_with_one_plate_and_six_loose_gears(part):
    assert part.is_valid
    assert len(part.solids()) == 7


def test_three_pairs_from_010_to_030(gear):
    assert gear.BACKLASHES == pytest.approx(EXPECTED)


def test_whole_coupon_fits_the_a1_bed(part):
    x, y, _ = measure.size(part)
    assert x < 256 and y < 256


def test_pins_are_at_the_theoretical_centre_distance(gear):
    plate = gear.plate()
    assert gear.WHEEL_X - gear.PINION_X == pytest.approx(37.5)
    mid = gear.GEAR_Z + gear.GEAR_FACE / 2
    for i in range(gear.PAIR_COUNT):
        for x in (gear.PINION_X, gear.WHEEL_X):
            assert measure.thickness(plate, (x, gear.pair_y(i), mid), X) == pytest.approx(
                gear.PIN_DIAMETER, abs=0.001
            )


@pytest.mark.parametrize("index", range(3))
def test_gears_mesh_at_375_with_the_bore_and_outside_diameters(gear, index):
    pinion, wheel = gear.gear_pair(EXPECTED[index])
    assert math.dist(pinion.center[:2], wheel.center[:2]) == pytest.approx(37.5)
    pinion_part, wheel_part = gear.meshed_pair(index)
    for body, outer_r, x in (
        (pinion_part, gear.PINION_OUTER_R, gear.PINION_X),
        (wheel_part, gear.WHEEL_OUTER_R, gear.WHEEL_X),
    ):
        assert len(body.solids()) == 1 and body.is_valid
        diameter_x, diameter_y, _ = measure.size(body)
        assert diameter_x == pytest.approx(2 * outer_r, abs=0.3)  # tip truncation trims the tips
        bore = measure.hole_at(body, (x, gear.pair_y(index), gear.GEAR_Z + 3), Z)
        assert bore.diameter == pytest.approx(gear.BORE_DIAMETER, abs=0.001)
    assert gear.BORE_DIAMETER == pytest.approx(6.1)  # 5 + 2 x CLEARANCE_LOOSE + HOLE_OVERSIZE


@pytest.mark.slow
@pytest.mark.parametrize("index", range(3))
def test_each_pair_has_its_backlash_and_no_interference(gear, index):
    pinion, wheel = gear.meshed_pair(index)
    assert volume(pinion & wheel) < 0.01
    axis_x, axis_y = gear.WHEEL_X, gear.pair_y(index)

    def touches(degrees: float) -> bool:
        turn = Pos(axis_x, axis_y, 0) * Rot(Z=degrees) * Pos(-axis_x, -axis_y, 0)
        return volume(pinion & (turn * wheel)) >= 1e-4

    free = []
    for sign in (1, -1):
        lo, hi = 0.0, 3.0
        for _ in range(16):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if touches(sign * mid) else (mid, hi)
        free.append(lo)
    wheel_pitch_r = gear.GEAR_MODULE * gear.WHEEL_TEETH / 2
    backlash = math.radians(sum(free)) * wheel_pitch_r * math.cos(math.radians(gear.PRESSURE_ANGLE))
    assert backlash == pytest.approx(EXPECTED[index], abs=0.005)
