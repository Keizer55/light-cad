"""Print plates (light_cad/plate.py, scripts/plate.py): layout on the A1 bed and the 3MF.

Everything is written to tmp_path; part scripts and projects/*/exports/ are only read.
"""

import importlib.util
import json
import re
import subprocess
import sys
import types
import zipfile

import pytest

pytest.importorskip("build123d")

from build123d import Box, Pos  # noqa: E402

from light_cad.parts import ROOT, load_module  # noqa: E402
from light_cad.plate import (  # noqa: E402
    BED_X,
    BED_Y,
    PLATE_MARGIN,
    layout,
    plate_files,
    print_blocks,
    write_3mf,
)

LAMP = "lamp-truncated-triangle"


def boxes(*sizes):
    """{name: box} resting at the origin, like print_blocks gives them."""
    return {
        f"b{index}": Pos(x / 2, y / 2, z / 2) * Box(x, y, z)
        for index, (x, y, z) in enumerate(sizes)
    }


def footprints(plate):
    return [item.shape.bounding_box() for item in plate]


def test_layout_keeps_every_block_inside_the_bed_on_z0_and_apart():
    plates = layout(boxes((60, 40, 10), (80, 30, 5), (50, 50, 20), (100, 20, 3)))
    assert len(plates) == 1
    boxes_ = footprints(plates[0])
    for box in boxes_:
        assert box.min.Z == pytest.approx(0, abs=1e-6)
        assert box.min.X >= PLATE_MARGIN - 1e-6 and box.max.X <= BED_X - PLATE_MARGIN + 1e-6
        assert box.min.Y >= PLATE_MARGIN - 1e-6 and box.max.Y <= BED_Y - PLATE_MARGIN + 1e-6
    for i, a in enumerate(boxes_):
        for b in boxes_[i + 1 :]:
            apart = (
                a.max.X <= b.min.X or b.max.X <= a.min.X or a.max.Y <= b.min.Y or b.max.Y <= a.min.Y
            )
            assert apart


def test_layout_centres_the_plate_on_the_bed():
    (plate,) = layout(boxes((40, 30, 10)))
    box = plate[0].shape.bounding_box()
    assert (box.min.X + box.max.X) / 2 == pytest.approx(BED_X / 2)
    assert (box.min.Y + box.max.Y) / 2 == pytest.approx(BED_Y / 2)


def test_layout_starts_another_plate_when_the_bed_is_full():
    plates = layout(boxes(*[(150, 150, 10)] * 3))
    assert [len(plate) for plate in plates] == [1, 1, 1]


def test_layout_refuses_a_block_bigger_than_the_bed():
    with pytest.raises(ValueError, match="does not fit the bed"):
        layout(boxes((250, 40, 10)))
    with pytest.raises(ValueError, match="does not fit the bed"):
        layout(boxes((40, 40, 300)))


def fake_piece(blocks=None, rotations=None):
    module = types.SimpleNamespace(build=lambda: Pos(5, 5, 50) * Box(10, 20, 30))
    if blocks:
        module.blocks = lambda: blocks
    if rotations:
        module.PRINT_ROTATIONS = rotations
    return module


def test_print_blocks_rests_each_block_on_the_bed_and_names_it():
    single = print_blocks(fake_piece(), "thing")
    assert list(single) == ["thing"]
    box = single["thing"].bounding_box()
    assert (box.min.X, box.min.Y, box.min.Z) == pytest.approx((0, 0, 0))

    module = fake_piece(
        blocks={"a": Box(10, 20, 30), "b": Box(5, 5, 5)}, rotations={"a": (90, 0, 0)}
    )
    named = print_blocks(module, "thing")
    assert sorted(named) == ["thing-a", "thing-b"]
    size = named["thing-a"].bounding_box().size
    assert (size.X, size.Y, size.Z) == pytest.approx((10, 30, 20))  # turned on its side


def test_print_blocks_refuses_a_rotation_for_an_unknown_block():
    with pytest.raises(ValueError, match="unknown blocks: nope"):
        print_blocks(fake_piece(blocks={"a": Box(1, 1, 1)}, rotations={"nope": (0, 0, 0)}), "thing")


def bottom_slab_volume(shape, height=1.0):
    box = shape.bounding_box()
    slab = Pos((box.min.X + box.max.X) / 2, (box.min.Y + box.max.Y) / 2, height / 2) * Box(
        box.size.X + 2, box.size.Y + 2, height
    )
    return (shape & slab).volume


def test_lamp_top_prints_upside_down_with_the_roof_on_the_bed():
    module = load_module(LAMP)
    as_modelled = bottom_slab_volume(module.build_top())
    printed = bottom_slab_volume(print_blocks(module, LAMP)[f"{LAMP}-top"])
    # The roof is a full slab; the open edge it had on the bed is only a thin wall.
    assert printed > 5 * as_modelled


def test_write_3mf_has_one_named_object_per_block_in_plate_coordinates(tmp_path):
    (plate,) = layout(boxes((60, 40, 10), (30, 30, 5)))
    path = write_3mf(plate, tmp_path / "out" / "two.3mf")
    with zipfile.ZipFile(path) as archive:
        model = archive.read("3D/3dmodel.model").decode()
    assert 'unit="millimeter"' in model
    names = re.findall(r'<object id="\d+" name="([^"]+)"', model)
    assert sorted(names) == ["b0", "b1"]
    assert len(re.findall(r"<item objectid=", model)) == 2
    xyz = [
        tuple(map(float, m))
        for m in re.findall(r'<vertex x="([-\d.e]+)" y="([-\d.e]+)" z="([-\d.e]+)"', model)
    ]
    assert min(z for _, _, z in xyz) == pytest.approx(0, abs=1e-6)
    assert (
        PLATE_MARGIN <= min(x for x, _, _ in xyz)
        and max(x for x, _, _ in xyz) <= BED_X - PLATE_MARGIN
    )


def test_plate_files_names_one_or_several_plates(tmp_path):
    assert [p.name for p in plate_files(boxes((40, 40, 5)), tmp_path, "one")] == ["one.3mf"]
    names = [p.name for p in plate_files(boxes(*[(150, 150, 5)] * 2), tmp_path, "two")]
    assert names == ["two-plate1.3mf", "two-plate2.3mf"]


def load_script(name):
    path = ROOT / "scripts" / f"{name}.py"
    module_spec = importlib.util.spec_from_file_location(f"lc_{name}", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


@pytest.mark.slow
def test_calibration_pieces_share_one_plate(tmp_path):
    plate = load_script("plate")
    pieces = ["calibration-holes", "calibration-clearance", "calibration-walls"]
    paths = plate.make_plates(pieces, tmp_path, "calibration")
    assert [path.name for path in paths] == ["calibration.3mf"]


def test_plate_worker_builds_a_validated_request_and_refuses_others(tmp_path):
    script = ROOT / "scripts" / "plate.py"
    exports = ROOT / "projects" / "calibration-fit" / "exports"
    before = sorted(path.name for path in exports.glob("*"))

    def run(request):
        return subprocess.run(
            [sys.executable, "-I", str(script), "--request", "--out", str(tmp_path / "out")],
            input=json.dumps(request),
            capture_output=True,
            text=True,
            timeout=300,
            cwd=ROOT,
        )

    done = run({"piece": "calibration-fit", "params": {}})
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out" / "calibration-fit.3mf").is_file()

    refused = run({"piece": "../../etc", "params": {}})
    assert refused.returncode != 0 and "refused" in refused.stderr
    assert sorted(path.name for path in exports.glob("*")) == before
