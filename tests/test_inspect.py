"""Inspection report (light_cad/report.py): structured feedback after a build.

Known solids with exact answers, the error paths, and one real piece end to end.
Nothing is written to disk; the piece-id tests use a temporary projects folder.
"""

import json
import math

import pytest

pytest.importorskip("build123d")
pytest.importorskip("numpy")

from build123d import Box, Compound, Cylinder, Pos  # noqa: E402

import light_cad  # noqa: E402
from light_cad.parts import Assembly  # noqa: E402
from light_cad.report import inspect_part  # noqa: E402

PART = '''"""A tiny part for the inspection tests."""

from build123d import Box

LENGTH = 20.0  # mm, length (X axis)


def build():
    return Box(LENGTH, 10, 5)
'''


@pytest.fixture
def parts_dir(tmp_path):
    folder = tmp_path / "my_parts"
    (folder / "zz-inspect-probe").mkdir(parents=True)
    (folder / "zz-inspect-probe" / "probe.py").write_text(PART, encoding="utf-8")
    return folder


def test_box_with_a_hole():
    report = inspect_part(Box(20, 10, 5) - Cylinder(2, 6))  # Ø4 through hole along Z
    json.dumps(report)  # the whole report is JSON-serialisable, no build123d objects
    assert list(report) == [
        "ok", "piece", "params", "identity", "blocks", "totals", "warnings", "errors"
    ]
    assert report["ok"] is True and report["piece"] is None and report["params"] == {}
    assert report["identity"] is None  # no piece id, no build identity
    assert report["warnings"] == [] and report["errors"] == []

    (block,) = report["blocks"]
    assert block["name"] == "part" and block["ok"] is True and block["is_valid"] is True
    assert block["solid_count"] == 1
    assert block["volume_mm3"] == pytest.approx(1000 - math.pi * 4 * 5, abs=1e-3)
    assert block["surface_mm2"] == pytest.approx(700 - 2 * math.pi * 4 + math.pi * 4 * 5, abs=1e-3)
    assert block["bbox_mm"] == {
        "min": [-10.0, -5.0, -2.5],
        "max": [10.0, 5.0, 2.5],
        "size": [20.0, 10.0, 5.0],
        "centre": [0.0, 0.0, 0.0],
    }
    assert block["holes"] == [{"axis": "Z", "diameter_mm": 4.0}]
    assert block["smallest_hole_mm"] == 4.0
    # The wall between the hole and the Y faces is (10 - 4) / 2 = 3 mm, sampled on a grid.
    assert block["min_wall_sampled_mm"] == pytest.approx(3.0, abs=0.05)
    assert block["overhang_mm2"] == {"over_45": 0.0, "over_60": 0.0, "over_80": 0.0}
    assert block["bed_contact_mm2"] == pytest.approx(200 - math.pi * 4, abs=0.05)
    assert block["warnings"] == [] and block["errors"] == []

    totals = report["totals"]
    assert totals["block_count"] == 1 and totals["solid_count"] == 1
    assert totals["volume_mm3"] == block["volume_mm3"]
    assert totals["bbox_mm"] == block["bbox_mm"]


def test_two_solids_and_named_blocks():
    two = Compound(children=[Box(10, 10, 10), Pos(30, 0, 0) * Box(10, 10, 10)])
    report = inspect_part(two)
    assert report["ok"] is True  # separate solids are fine unless one is expected
    assert report["blocks"][0]["solid_count"] == 2
    assert report["warnings"] == []

    strict = inspect_part(two, expect_single_solid=True)
    assert strict["ok"] is True  # a warning, not an error
    assert strict["warnings"] == ["part: 2 separate solids in one block, expected a single solid"]

    blocks = inspect_part({"base": Box(20, 10, 5), "lid": Pos(0, 0, 20) * Box(20, 10, 2)})
    assert [b["name"] for b in blocks["blocks"]] == ["base", "lid"]
    assert blocks["totals"]["block_count"] == 2 and blocks["totals"]["solid_count"] == 2
    assert blocks["totals"]["volume_mm3"] == pytest.approx(1000 + 400)
    assert blocks["totals"]["bbox_mm"]["size"] == [20.0, 10.0, 23.5]
    json.dumps(blocks)

    assembly = inspect_part(Assembly(shapes={"only": Box(5, 5, 5)}))
    assert assembly["ok"] is True and assembly["blocks"][0]["name"] == "only"


def test_empty_shape_is_reported_not_raised():
    report = inspect_part(Compound(children=[]))
    json.dumps(report)
    assert report["ok"] is False
    (block,) = report["blocks"]
    assert block["ok"] is False and block["solid_count"] == 0 and block["volume_mm3"] == 0.0
    assert block["holes"] == [] and block["min_wall_sampled_mm"] is None
    assert report["errors"] == ["part: no solids", "part: volume is not positive (0 mm³)"]

    assert inspect_part({})["ok"] is False
    assert inspect_part({})["errors"] == ["no blocks to inspect"]


def test_print_facts_can_be_skipped():
    report = inspect_part(Box(20, 10, 5) - Cylinder(2, 6), print_facts=False)
    (block,) = report["blocks"]
    assert block["ok"] is True
    assert block["holes"] == [{"axis": "Z", "diameter_mm": 4.0}]  # holes are still reported
    assert block["min_wall_sampled_mm"] is None and block["overhang_mm2"] is None
    assert block["bed_contact_mm2"] is None and block["tip_ratio"] is None
    json.dumps(report)


def test_thin_wall_warns_but_stays_ok():
    report = inspect_part(Box(20, 0.6, 10))  # a 0.6 mm wall, below MIN_WALL (1.2 mm)
    assert report["ok"] is True
    assert any("below MIN_WALL" in warning for warning in report["warnings"])


def test_piece_id_with_params(parts_dir):
    report = inspect_part("zz-inspect-probe", {"LENGTH": 30}, projects_dir=parts_dir)
    json.dumps(report)
    assert report["ok"] is True and report["piece"] == "zz-inspect-probe"
    assert report["params"] == {"LENGTH": 30.0}
    assert report["identity"]["piece"] == "zz-inspect-probe"
    assert report["identity"]["params"]["LENGTH"] == 30.0
    assert len(report["identity"]["fingerprint"]) == 64
    (block,) = report["blocks"]
    assert block["bbox_mm"]["size"] == [30.0, 10.0, 5.0]
    assert block["bbox_mm"]["min"] == [0.0, 0.0, 0.0]  # print orientation, resting on z = 0

    default = inspect_part("zz-inspect-probe", projects_dir=parts_dir)
    assert default["params"] == {} and default["blocks"][0]["bbox_mm"]["size"][0] == 20.0


def test_bad_requests_raise(parts_dir):
    with pytest.raises(light_cad.RequestError):  # unknown piece
        inspect_part("nope", projects_dir=parts_dir)
    with pytest.raises(light_cad.RequestError):  # value outside the parameter bounds
        inspect_part("zz-inspect-probe", {"LENGTH": 1000}, projects_dir=parts_dir)
    with pytest.raises(light_cad.RequestError):  # unknown parameter
        inspect_part("zz-inspect-probe", {"OTHER": 1}, projects_dir=parts_dir)
    with pytest.raises(ValueError, match="params only apply"):
        inspect_part(Box(1, 1, 1), {"LENGTH": 30})
    with pytest.raises(TypeError, match="target must be"):
        inspect_part(42)
    with pytest.raises(TypeError, match="not a shape"):
        inspect_part({"base": "not a shape"})


def test_exported_lazily_from_the_package():
    assert light_cad.inspect_part is inspect_part
    assert "inspect_part" in light_cad.__all__


def test_real_piece_end_to_end():
    report = inspect_part("calibration-holes")
    json.dumps(report)
    assert report["ok"] is True and report["piece"] == "calibration-holes"
    assert report["totals"]["solid_count"] == 1
    assert report["blocks"][0]["smallest_hole_mm"] == 2.0  # holes from 2 to 10 mm
    assert report["blocks"][0]["bbox_mm"]["min"][2] == 0.0
