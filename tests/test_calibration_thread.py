"""Critical measures of projects/calibration-thread/: bolt sizes, nut clearances, pair fit."""

import pytest

pytest.importorskip("build123d")
pytest.importorskip("bd_warehouse")

from build123d import Align, Box, Cylinder, Pos, Rot  # noqa: E402

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

EXPECTED = (0.10, 0.20, 0.30, 0.40)
MAJOR = {"M8": 8.0, "Tr10": 10.0}
CENTRED = (Align.CENTER, Align.CENTER, Align.MIN)


@pytest.fixture(scope="module")
def thread():
    return load_module("calibration-thread")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-thread")


def volume(shape) -> float:
    return 0.0 if shape is None else sum(abs(s.volume) for s in shape.solids())


def at_origin(shape, x: float, y: float):
    return Pos(-x, -y, 0) * shape


def test_is_valid_with_two_bolts_and_eight_nuts(part):
    assert part.is_valid
    assert len(part.solids()) == 10


def test_four_nuts_per_size_from_010_to_040(thread):
    assert thread.CLEARANCES == pytest.approx(EXPECTED)


def test_whole_coupon_fits_the_a1_bed(part):
    x, y, _ = measure.size(part)
    assert x < 256 and y < 256


@pytest.mark.parametrize("size", ["M8", "Tr10"])
def test_bolt_is_nominal_with_the_threaded_length(thread, size):
    bolt = at_origin(thread.bolt(size), thread.bolt_x(), thread.SIZES[size][0])
    assert len(bolt.solids()) == 1 and bolt.is_valid
    assert measure.size(bolt)[2] == pytest.approx(thread.HEAD_HEIGHT + thread.BOLT_THREAD_LENGTH)
    # One pitch in the middle of the thread: its crests sweep the whole major diameter.
    mid = thread.HEAD_HEIGHT + thread.BOLT_THREAD_LENGTH / 2
    slab = bolt & (Pos(0, 0, mid - 1.5) * Box(30, 30, 3.0, align=CENTRED))
    diameter_x, diameter_y, _ = measure.size(slab)
    assert diameter_x == pytest.approx(MAJOR[size], abs=0.02)
    assert diameter_y == pytest.approx(MAJOR[size], abs=0.02)


@pytest.mark.parametrize("size", ["M8", "Tr10"])
def test_each_nut_crest_is_the_minor_diameter_plus_its_clearance(thread, size):
    y = thread.SIZES[size][0]
    nominal = thread.thread(size, thread.NUT_HEIGHT, False, 0.0, ("fade", "fade"))
    for i, clearance in enumerate(EXPECTED):
        nut = at_origin(thread.nut(size, i), thread.nut_x(i), y)
        assert len(nut.solids()) == 1 and nut.is_valid
        crest_r = nominal.apex_radius + clearance
        # Away from the lead-in cones, the thread reaches exactly the crest radius.
        band = thread.NUT_HEIGHT - 4 * thread.LEAD_CHAMFER
        inside = Pos(0, 0, 2 * thread.LEAD_CHAMFER) * Cylinder(crest_r - 0.01, band, align=CENTRED)
        reach = Pos(0, 0, 2 * thread.LEAD_CHAMFER) * Cylinder(crest_r + 0.05, band, align=CENTRED)
        assert volume(nut & inside) == pytest.approx(0.0, abs=1e-6)
        assert volume(nut & reach) > 0.1
        assert measure.size(nut)[2] == pytest.approx(thread.NUT_HEIGHT)


@pytest.mark.slow
@pytest.mark.parametrize("size", ["M8", "Tr10"])
def test_tightest_nut_screws_onto_its_bolt_without_interference(thread, size):
    y = thread.SIZES[size][0]
    bolt = at_origin(thread.bolt(size), thread.bolt_x(), y)
    nut = Pos(0, 0, thread.HEAD_HEIGHT + 3.0) * at_origin(thread.nut(size, 0), thread.nut_x(0), y)
    # The nut finds its phase on the bolt: some rotation must clear it.
    best = min(volume(bolt & (Rot(Z=10 * k) * nut)) for k in range(36))
    assert best < 0.01
