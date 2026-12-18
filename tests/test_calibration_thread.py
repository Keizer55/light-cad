"""Critical measures of projects/calibration-thread/: bolts, nuts, crests, pitch, volumes."""

import math

import pytest

pytest.importorskip("build123d")
pytest.importorskip("bd_warehouse")

# Building the threaded coupon and probing its crests is the slowest geometry in the
# suite (minutes on a small machine), so the whole module is in the slow tier: the
# fast/CI subset deselects it, the full suite (and scheduled CI) still runs it.
pytestmark = pytest.mark.slow

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
BED = 256.0  # mm, from docs/printer.md
SAMPLES = 48  # z positions per pitch when looking for the crests
# Volumes of the first verified build (mm3). A failed thread boolean leaves a valid solid with
# most of the thread missing, so the volumes are pinned within 1 %.
BOLT_VOLUME = {"M10": 4356.1, "Tr12": 4968.3}
NUT_VOLUME = {
    ("M10", 0.10): 3520.5, ("M10", 0.20): 3491.6, ("M10", 0.30): 3461.5, ("M10", 0.40): 3431.0,
    ("Tr12", 0.20): 3852.1, ("Tr12", 0.35): 3788.3, ("Tr12", 0.50): 3723.1, ("Tr12", 0.65): 3656.1,
}


@pytest.fixture(scope="module")
def thread():
    return load_module("calibration-thread")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-thread")


def solid_at(part, x, y):
    """The one solid of the coupon whose axis is at (x, y)."""
    found = [s for s in part.solids() if s.bounding_box().min.X < x < s.bounding_box().max.X
             and s.bounding_box().min.Y < y < s.bounding_box().max.Y]
    assert len(found) == 1, (x, y, len(found))
    return found[0]


def radial_profile(shape, x, y, z0, pitch):
    """Distance from the axis to the first and last material along +X, over one pitch of z."""
    first, last = [], []
    for k in range(SAMPLES):
        z = z0 + pitch * k / SAMPLES
        # The line goes through the axis: keep the +X side only (distances are signed).
        intervals = [i for i in measure.spans(shape, (x, y, z), X) if i[1] > 0]
        first.append(intervals[0][0])
        last.append(intervals[-1][1])
    return first, last


def tooth_starts(shape, x, y, radius, low, high):
    """Where a line parallel to the axis, at `radius`, enters material between z=low and z=high."""
    spans = measure.spans(shape, (x + radius, y, 0), Z)
    return [s for s, e in spans if s > low and e < high]


def test_is_valid_with_two_bolts_and_eight_nuts(part):
    assert part.is_valid
    assert len(part.solids()) == 10
    assert all(len(s.solids()) == 1 and s.is_valid for s in part.solids())


@pytest.mark.parametrize("name", ["M10", "Tr12"])
def test_clearances_and_sizes_are_the_specified_ones(thread, name):
    fam = thread.family(name)
    expected = {"M10": (0.10, 0.20, 0.30, 0.40), "Tr12": (0.20, 0.35, 0.50, 0.65)}[name]
    assert fam["clearances"] == pytest.approx(expected)
    assert (fam["diameter"], fam["pitch"]) == {"M10": (10.0, 1.5), "Tr12": (12.0, 3.0)}[name]


@pytest.mark.parametrize("name", ["M10", "Tr12"])
def test_bolt_diameter_over_the_crests(thread, part, name):
    fam = thread.family(name)
    x, y = thread.axis(fam, None)
    z0 = thread.HEAD_HEIGHT + 4 * fam["pitch"]
    _, last = radial_profile(solid_at(part, x, y), x, y, z0, fam["pitch"])
    assert 2 * max(last) == pytest.approx(thread.bolt_crest_diameter(fam), abs=0.02)
    assert thread.bolt_crest_diameter(fam) == pytest.approx(fam["diameter"] - 0.2)


@pytest.mark.parametrize("name", ["M10", "Tr12"])
def test_nut_bore_at_the_crests_for_every_clearance(thread, part, name):
    fam = thread.family(name)
    for i, clearance in enumerate(fam["clearances"]):
        x, y = thread.axis(fam, i)
        z0 = fam["nut_height"] / 2
        first, _ = radial_profile(solid_at(part, x, y), x, y, z0, fam["pitch"])
        assert 2 * min(first) == pytest.approx(thread.nut_crest_bore(fam, clearance), abs=0.02)


def test_nut_bores_match_the_readme_table(thread):
    m10, tr = thread.family("M10"), thread.family("Tr12")
    assert [round(thread.nut_crest_bore(m10, c), 2) for c in m10["clearances"]] == [
        8.38, 8.58, 8.78, 8.98]
    assert [round(thread.nut_crest_bore(tr, c), 2) for c in tr["clearances"]] == [
        9.20, 9.50, 9.80, 10.10]


@pytest.mark.parametrize("name", ["M10", "Tr12"])
def test_pitch_is_exact_on_bolt_and_on_every_nut(thread, part, name):
    """Compensation must be radial only: a changed pitch binds after a few turns."""
    fam = thread.family(name)
    pitch = fam["pitch"]
    x, y = thread.axis(fam, None)
    bolt_radius = fam["diameter"] / 2 - thread.BOLT_COMPENSATION - 0.25
    top = thread.HEAD_HEIGHT + thread.BOLT_THREAD_LENGTH
    starts = tooth_starts(solid_at(part, x, y), x, y, bolt_radius,
                          thread.HEAD_HEIGHT + pitch, top - fam["chamfer"] - pitch)
    assert len(starts) >= 0.6 * thread.BOLT_THREAD_LENGTH / pitch  # most of the turns
    steps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
    assert steps == pytest.approx([pitch] * len(steps), abs=0.005)
    for i, clearance in enumerate(fam["clearances"]):
        x, y = thread.axis(fam, i)
        radius = thread.nut_crest_bore(fam, clearance) / 2 + 0.25
        low, high = fam["chamfer"] + 0.2, fam["nut_height"] - fam["chamfer"] - 0.2
        starts = tooth_starts(solid_at(part, x, y), x, y, radius, low, high)
        assert len(starts) >= 2, (name, clearance)
        steps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
        assert steps == pytest.approx([pitch] * len(steps), abs=0.005)


def test_threaded_length_and_nut_height(thread, part):
    for name in thread.FAMILIES:
        fam = thread.family(name)
        x, y = thread.axis(fam, None)
        box = solid_at(part, x, y).bounding_box()
        assert box.size.Z == pytest.approx(thread.HEAD_HEIGHT + thread.BOLT_THREAD_LENGTH, abs=0.1)
        for i in range(4):
            x, y = thread.axis(fam, i)
            # Away from the label, which stands 0.6 mm proud of the top face.
            height = measure.thickness(part, (x + 10.0, y, fam["nut_height"] / 2), Z)
            assert height == pytest.approx(fam["nut_height"], abs=0.05)


def test_hexagons_are_22_across_the_flats(thread, part):
    for name in thread.FAMILIES:
        fam = thread.family(name)
        for index in (None, 0, 3):
            x, y = thread.axis(fam, index)
            z = 3.0 if index is None else fam["nut_height"] / 2
            # The line crosses the bore of a nut, so take the outline, not one stretch.
            across = measure.outline(solid_at(part, x, y), (x + 2.0, y + 9.0, z), Y).length
            assert across == pytest.approx(22.0, abs=0.02)


def test_every_thread_is_in_the_solid_by_volume(thread, part):
    """A valid, single, non-interfering nut can still be missing its thread."""
    for name in thread.FAMILIES:
        fam = thread.family(name)
        x, y = thread.axis(fam, None)
        assert solid_at(part, x, y).volume == pytest.approx(BOLT_VOLUME[name], rel=0.01)
        for i, clearance in enumerate(fam["clearances"]):
            x, y = thread.axis(fam, i)
            nut = solid_at(part, x, y)
            assert nut.volume == pytest.approx(NUT_VOLUME[(name, clearance)], rel=0.01)
            # Heavier than the same hex nut with a plain bore at the groove floor (no thread at
            # all), and lighter than one bored at the crests (the thread filling every groove).
            comp = thread.nut_compensation(clearance)
            floor = fam["diameter"] / 2 + comp + 0.1  # bd_warehouse interference / 2
            crest = thread.nut_crest_bore(fam, clearance) / 2
            hexagon = 3 * math.sqrt(3) / 2 * thread.HEX_RADIUS**2
            h = fam["nut_height"]
            no_thread = (hexagon - math.pi * floor**2) * h
            full = (hexagon - math.pi * crest**2) * h
            assert nut.volume > no_thread + 50
            assert nut.volume < full


def test_label_is_on_every_nut_and_head(thread, part):
    for name in thread.FAMILIES:
        fam = thread.family(name)
        for index in (None, 0, 1, 2, 3):
            x, y = thread.axis(fam, index)
            box = solid_at(part, x, y).bounding_box()
            top = thread.HEAD_HEIGHT + thread.BOLT_THREAD_LENGTH if index is None \
                else fam["nut_height"] + thread.LABEL_HEIGHT
            assert box.max.Z == pytest.approx(top, abs=0.1)


def test_parts_do_not_touch_and_fit_the_bed(thread, part):
    boxes = [s.bounding_box() for s in part.solids()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            apart = a.max.X < b.min.X or b.max.X < a.min.X or a.max.Y < b.min.Y or b.max.Y < a.min.Y
            assert apart
    length, depth, _ = measure.size(part)
    assert max(length, depth) < BED
