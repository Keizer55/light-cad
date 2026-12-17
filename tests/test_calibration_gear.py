"""Critical measures of projects/calibration-gear/: plate, shafts, tooth thickness, spans, mesh."""

import math

import pytest

pytest.importorskip("build123d")
pytest.importorskip("py_gearworks")

from build123d import Edge, Plane, Pos  # noqa: E402

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Z = (1, 0, 0), (0, 0, 1)
BED = 256.0  # mm, from docs/printer.md
INV_20 = math.tan(math.radians(20)) - math.radians(20)  # involute function of 20 degrees
# Span over k teeth (3 for the pinion, 4 for the wheel), from the README, for pairs 0.10/0.25/0.40.
SPAN = {"pinion": (11.441, 11.366, 11.291), "wheel": (16.079, 16.004, 15.929)}
SPAN_TEETH = {"pinion": 3, "wheel": 4}


@pytest.fixture(scope="module")
def gear():
    return load_module("calibration-gear")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-gear")


def solid_at(part, x, y):
    found = [s for s in part.solids() if s.bounding_box().min.X < x < s.bounding_box().max.X
             and s.bounding_box().min.Y < y < s.bounding_box().max.Y]
    assert len(found) == 1, (x, y, len(found))
    return found[0]


def gear_solid(gear, part, index, which):
    """The printed gear `which` ("pinion" or "wheel") of pair `index`, and where its axis is."""
    (px, py), (wx, wy) = gear.print_positions(index)
    x, y = (px, py) if which == "pinion" else (wx, wy)
    return solid_at(part, x, y), x, y


def teeth(gear, which):
    return gear.PINION_TEETH if which == "pinion" else gear.WHEEL_TEETH


def pitch_circle(gear, solid, which, x, y):
    """(tooth thickness along the pitch circle, angle of one tooth centre in degrees)."""
    radius = gear.MODULE * teeth(gear, which) / 2
    circle = Edge.make_circle(radius, Plane.XY.offset(gear.FACE_WIDTH / 2))
    common = (Pos(x, y, 0) * circle).intersect(solid)
    shapes = common if isinstance(common, list) else [common]
    arcs = [e for item in shapes for e in item.edges()]
    longest = max(arcs, key=lambda e: e.length)
    mid = longest @ 0.5
    return sum(e.length for e in arcs) / teeth(gear, which), math.degrees(
        math.atan2(mid.Y - y, mid.X - x)
    )


def test_is_valid_with_one_plate_and_six_gears(part):
    assert part.is_valid
    assert len(part.solids()) == 7
    assert all(len(s.solids()) == 1 and s.is_valid for s in part.solids())


def test_three_pairs_with_the_specified_backlash(gear):
    assert gear.BACKLASHES == pytest.approx((0.10, 0.25, 0.40))
    assert (gear.MODULE, gear.PINION_TEETH, gear.WHEEL_TEETH) == (1.5, 20, 30)
    assert gear.PRESSURE_ANGLE == 20.0


def test_centre_distance_between_the_pin_holes(gear, part):
    plate = solid_at(part, gear.PLATE_CENTRE_X, 0)
    holes = measure.holes(plate, Z)
    assert len(holes) == 2
    a, b = holes
    assert (a.center - b.center).length == pytest.approx(37.5, abs=0.02)
    assert gear.CENTRE_DISTANCE == pytest.approx(37.5)
    for hole in holes:
        assert hole.diameter == pytest.approx(5.30, abs=0.02)


def test_plate_thickness_and_rings(gear, part):
    plate = solid_at(part, gear.PLATE_CENTRE_X, 0)
    assert measure.thickness(plate, (gear.PLATE_CENTRE_X, 20.0, 1.0), Z) == pytest.approx(8.0)
    # Between the hole (r 2.65) and the ring's edge (r 4.5): plate plus the 0.6 mm ring.
    assert measure.thickness(plate, (gear.CENTRE_DISTANCE + 3.5, 0, 4.0), Z) == pytest.approx(
        8.6, abs=0.01
    )


@pytest.mark.parametrize("which", ["pinion", "wheel"])
def test_bore_and_face_width_of_every_gear(gear, part, which):
    for index in range(3):
        solid, x, y = gear_solid(gear, part, index, which)
        assert measure.hole_at(solid, (x, y, 4.5), Z).diameter == pytest.approx(5.30, abs=0.02)
        # Away from the label, which is on the +X side and stands 0.6 mm proud of the face.
        assert measure.thickness(solid, (x, y + 8.0, 3.0), Z) == pytest.approx(9.0, abs=0.05)


@pytest.mark.parametrize("which", ["pinion", "wheel"])
def test_outside_diameter(gear, part, which):
    solid, x, y = gear_solid(gear, part, 0, which)
    _, angle = pitch_circle(gear, solid, which, x, y)
    direction = (math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0)
    spans = [i for i in measure.spans(solid, (x, y, 4.5), direction) if i[1] > 0]
    expected = gear.MODULE * (teeth(gear, which) + 2)
    assert 2 * spans[-1][1] == pytest.approx(expected, abs=0.05)
    assert expected == pytest.approx({"pinion": 33.0, "wheel": 48.0}[which])


@pytest.mark.parametrize("which", ["pinion", "wheel"])
def test_span_over_teeth_for_every_pair(gear, part, which):
    """Caliper span across k teeth, from the measured tooth thickness at the pitch circle."""
    z, k = teeth(gear, which), SPAN_TEETH[which]
    rp = gear.MODULE * z / 2
    rb = rp * math.cos(math.radians(gear.PRESSURE_ANGLE))
    base_pitch = math.pi * gear.MODULE * math.cos(math.radians(gear.PRESSURE_ANGLE))
    for index in range(3):
        solid, x, y = gear_solid(gear, part, index, which)
        thickness, _ = pitch_circle(gear, solid, which, x, y)
        base_thickness = rb * (thickness / rp + 2 * INV_20)
        span = (k - 1) * base_pitch + base_thickness
        assert span == pytest.approx(SPAN[which][index], abs=0.02), (which, index)


def test_pair_backlash_at_the_pitch_circle(gear, part):
    """The tooth thinning of each pair adds up to the backlash asked for, over cos(20 deg)."""
    for index, backlash in enumerate(gear.BACKLASHES):
        total = 0.0
        for which in ("pinion", "wheel"):
            solid, x, y = gear_solid(gear, part, index, which)
            thickness, _ = pitch_circle(gear, solid, which, x, y)
            total += thickness
        play = math.pi * gear.MODULE - total
        assert play == pytest.approx(backlash / math.cos(math.radians(20)), abs=0.02)


def common_volume(a, b):
    common = a.intersect(b)
    if common is None:
        return 0.0
    shapes = common if isinstance(common, list) else [common]
    return sum(s.volume for item in shapes for s in item.solids())


def test_every_pair_meshes_without_interference_at_37_5(gear):
    for index in range(3):
        pinion, wheel = gear.assembled(index)
        assert common_volume(pinion, wheel) < 0.01, index


def test_the_interference_check_can_fail(gear):
    """Control: the same pair with the shafts 0.3 mm too close must overlap clearly."""
    pinion, wheel = gear.assembled(0)
    assert common_volume(pinion, Pos(-0.3, 0, 0) * wheel) > 1.0


def test_fits_the_bed(part):
    length, depth, _ = measure.size(part)
    assert max(length, depth) < BED


def test_printed_parts_do_not_touch(part):
    boxes = [s.bounding_box() for s in part.solids()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            apart = a.max.X < b.min.X or b.max.X < a.min.X or a.max.Y < b.min.Y or b.max.Y < a.min.Y
            assert apart
