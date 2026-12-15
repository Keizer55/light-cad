"""Print facts (light_cad/printfacts.py, scripts/print_facts.py): geometry of each block as printed.

Known solids with exact answers, then two real pieces end to end. Nothing is written to disk.
"""

import json
import math
import subprocess
import sys
from dataclasses import asdict

import pytest

pytest.importorskip("build123d")
pytest.importorskip("numpy")

from build123d import Align, Box, Cylinder, Face, Pos, Rot, Solid, Wire  # noqa: E402

from light_cad.parts import ROOT, cache_builders, load_module  # noqa: E402
from light_cad.plate import print_blocks  # noqa: E402
from light_cad.printfacts import (  # noqa: E402
    MIN_CONTACT_RATIO,
    block_facts,
    piece_facts,
    print_shapes,
    to_markdown,
)
from light_cad.tolerances import MIN_WALL  # noqa: E402

LAMP = "lamp-truncated-triangle"


def on_bed(shape):
    """`shape` moved so its bounding box starts at the origin (resting on z = 0)."""
    box = shape.bounding_box()
    return Pos(-box.min.X, -box.min.Y, -box.min.Z) * shape


def profile_extrusion(points, depth):
    """A prism: the polygon `points` (x, z) in the XZ plane, extruded `depth` mm along +Y."""
    face = Face(Wire.make_polygon([(x, 0, z) for x, z in points], close=True))
    solid = Solid.extrude(face, (0, depth, 0))
    return on_bed(solid)


def test_box_on_the_bed():
    facts = block_facts("box", on_bed(Box(20, 10, 25)))
    assert facts.size_mm == pytest.approx((20, 10, 25), abs=1e-3)
    assert facts.volume_mm3 == pytest.approx(20 * 10 * 25)
    assert facts.surface_mm2 == pytest.approx(2 * (200 + 500 + 250))
    assert facts.bed_contact_mm2 == pytest.approx(200)
    assert facts.first_layer_ratio == pytest.approx(1.0)
    assert facts.tip_ratio == pytest.approx(2.5)
    assert facts.overhang_mm2 == {"over_45": 0, "over_60": 0, "over_80": 0}
    assert facts.holes == [] and facts.smallest_hole_mm is None
    assert facts.min_wall_sampled_mm == pytest.approx(10)  # the narrowest way through
    assert facts.warnings == []


def test_vertical_and_horizontal_holes():
    block = Box(40, 30, 20) - Pos(-10, 0, 0) * Cylinder(2.5, 20)
    block -= Pos(10, 0, 3) * (Rot(0, 90, 0) * Cylinder(1.5, 40))  # along X, low in the block
    facts = block_facts("holes", on_bed(block))
    assert facts.holes == [
        {"axis": "X", "diameter_mm": 3.0},
        {"axis": "Z", "diameter_mm": 5.0},
    ]
    assert facts.smallest_hole_mm == pytest.approx(3.0)
    assert not any("small holes" in warning for warning in facts.warnings)


def test_small_hole_warns():
    facts = block_facts("pin-hole", on_bed(Box(20, 20, 10) - Cylinder(1.0, 10)))
    assert facts.smallest_hole_mm == pytest.approx(2.0)
    assert any("small holes" in warning for warning in facts.warnings)


def test_mushroom_has_a_horizontal_overhang():
    stem_radius, head_radius = 3.0, 10.0
    mushroom = Cylinder(stem_radius, 10, align=(Align.CENTER, Align.CENTER, Align.MIN)) + Pos(
        0, 0, 10
    ) * Cylinder(head_radius, 4, align=(Align.CENTER, Align.CENTER, Align.MIN))
    facts = block_facts("mushroom", on_bed(mushroom))
    underside = math.pi * (head_radius**2 - stem_radius**2)
    # The mesh is a polygon inside the circle: it can only fall short, by well under 2 %.
    for bucket in ("over_45", "over_60", "over_80"):
        assert facts.overhang_mm2[bucket] == pytest.approx(underside, rel=0.02)
    assert facts.bed_contact_mm2 == pytest.approx(math.pi * stem_radius**2, rel=0.02)
    assert facts.first_layer_ratio < MIN_CONTACT_RATIO
    assert any("small bed contact" in warning for warning in facts.warnings)
    assert any("past 60" in warning for warning in facts.warnings)
    assert any("bridges" in warning for warning in facts.warnings)


def test_overhang_angle_buckets():
    # Prism 10 deep: a column with a top that leans out by `lean` over 10 mm of height. The
    # slanted underside is atan(lean / 10) from vertical and sqrt(lean² + 10²) × 10 mm² large.
    def prism(lean):
        return profile_extrusion([(0, 0), (10, 0), (10, 20), (-lean, 20), (0, 10)], 10)

    gentle = block_facts("gentle", prism(5))  # 26.6 deg: prints without support
    assert gentle.overhang_mm2 == {"over_45": 0, "over_60": 0, "over_80": 0}

    steep = block_facts("steep", prism(30))  # 71.6 deg: past 45 and 60, not a bridge
    area = math.hypot(30, 10) * 10
    assert steep.overhang_mm2["over_45"] == pytest.approx(area, rel=1e-3)
    assert steep.overhang_mm2["over_60"] == pytest.approx(area, rel=1e-3)
    assert steep.overhang_mm2["over_80"] == 0
    assert any("past 60" in warning for warning in steep.warnings)
    assert not any("bridges" in warning for warning in steep.warnings)


def test_faces_within_one_layer_of_the_bed_are_not_overhangs():
    # A 45 deg underside that starts on z = 0 is the first layer, not an overhang.
    flare = profile_extrusion([(0, 0), (10, 0), (10, 0.1), (-10, 0.1), (-10, 0.05)], 10)
    facts = block_facts("flare", flare)
    assert facts.overhang_mm2["over_80"] == 0


def test_thin_wall_is_flagged():
    wall = block_facts("wall", on_bed(Box(0.6, 20, 20)))
    assert wall.min_wall_sampled_mm == pytest.approx(0.6, abs=1e-3)
    assert wall.below_min_wall and wall.below_two_nozzles
    assert any("MIN_WALL" in warning for warning in wall.warnings)

    sturdy = block_facts("wall", on_bed(Box(3.0, 20, 20)))
    assert sturdy.min_wall_sampled_mm == pytest.approx(3.0, abs=1e-3)
    assert not sturdy.below_min_wall and sturdy.min_wall_sampled_mm >= MIN_WALL


def polygon_ring(sides, circumradius, wall, height, turn=0.0):
    """A regular polygon tube: outer circumradius, `wall` mm thick, `height` mm tall."""

    def corners(radius):
        return [
            (
                radius * math.cos(math.radians(turn + 360 * i / sides)),
                radius * math.sin(math.radians(turn + 360 * i / sides)),
                0,
            )
            for i in range(sides)
        ]

    inner = circumradius - wall / math.cos(math.pi / sides)
    face = Face(
        Wire.make_polygon(corners(circumradius), close=True),
        [Wire.make_polygon(corners(inner), close=True)],
    )
    return on_bed(Solid.extrude(face, (0, 0, height)))


@pytest.mark.parametrize(
    ("sides", "turn"),
    [(6, 0.0), (6, 30.0), (4, 45.0), (4, 0.0)],
    ids=["hexagon", "hexagon-turned", "square-on-diagonal", "square"],
)
def test_ring_walls_measure_the_wall_not_the_corner_chord(sides, turn):
    # Rays that clip a corner of an oblique wall cross short slivers; the thickness is 2 mm.
    facts = block_facts("ring", polygon_ring(sides, 30.0, 2.0, 10.0, turn))
    assert facts.min_wall_sampled_mm == pytest.approx(2.0, rel=0.05)
    assert not facts.below_min_wall


def test_too_big_for_the_bed_warns():
    facts = block_facts("huge", on_bed(Box(300, 20, 5)))
    assert any("does not fit the bed" in warning for warning in facts.warnings)


def test_markdown_and_json_of_a_fake_piece():
    facts = {
        "piece": "fake",
        "material": None,
        "blocks": [asdict(block_facts("fake", on_bed(Box(20, 10, 25))))],
        "bed": {},
    }
    assert json.loads(json.dumps(facts))["blocks"][0]["name"] == "fake"
    text = to_markdown(facts)
    assert "| fake |" in text and "Warnings:" in text and "- none" in text


def test_calibration_walls_end_to_end():
    facts = piece_facts("calibration-walls")
    assert facts["piece"] == "calibration-walls" and facts["material"] is None
    assert facts["blocks"]
    block = facts["blocks"][0]
    assert block["volume_mm3"] > 0 and block["bed_contact_mm2"] > 0
    assert block["min_wall_sampled_mm"] is not None
    assert "calibration-walls" in to_markdown(facts)


def test_print_shapes_match_plate_print_blocks():
    module = cache_builders(load_module(LAMP))
    mine, theirs = print_shapes(module, LAMP), print_blocks(module, LAMP)
    assert mine.keys() == theirs.keys()
    for name in mine:
        for ours, plate in zip(
            mine[name].bounding_box().size, theirs[name].bounding_box().size, strict=True
        ):
            assert ours == pytest.approx(plate, abs=1e-6)


def test_lamp_top_prints_roof_down():
    module = load_module(LAMP)
    shapes = print_shapes(module, LAMP)
    printed = block_facts("top", shapes[f"{LAMP}-top"])
    as_modelled = block_facts("top-modelled", on_bed(module.build_top()))
    # Roof down it sits on its large flat roof; as modelled it rests on its rim.
    assert printed.bed_contact_mm2 > 3 * as_modelled.bed_contact_mm2
    assert printed.first_layer_ratio > MIN_CONTACT_RATIO
    assert printed.min_wall_sampled_mm is None or printed.min_wall_sampled_mm == pytest.approx(
        MIN_WALL, abs=0.01
    )
    assert not printed.below_min_wall


def test_script_prints_markdown_and_rejects_unknown_pieces():
    script = str(ROOT / "scripts" / "print_facts.py")
    unknown = subprocess.run(
        [sys.executable, script, "no-such-piece"], capture_output=True, text=True, check=False
    )
    assert unknown.returncode == 2 and "unknown piece" in unknown.stderr
    ok = subprocess.run(
        [sys.executable, script, "calibration-fit", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0
    assert json.loads(ok.stdout)["blocks"]
