"""Where a critical measure was taken: the end points that the catalog draws as a dimension.

Everything generated goes to tmp_path; the part scripts and projects/*/exports/ are only read.
"""

import importlib.util

import pytest

pytest.importorskip("build123d")

from build123d import Box, Cylinder, Pos, Rotation  # noqa: E402

from common import measure, spec  # noqa: E402
from common.parts import ROOT, load_module, piece_ids  # noqa: E402

X = (1, 0, 0)
Y = (0, 1, 0)
Z = (0, 0, 1)

# Rows whose value is a constant or is computed from several places: they have no end points.
NO_LOCATION = {
    "calibration-clearance": {
        "Smallest clearance per side",
        "Largest clearance per side",
        "Clearance step",
        "Lead chamfer",
    },
    "calibration-fit": {"Hole pitch"},
    "lamp-fit-sample": {"Clearance per side = (socket inner − tube outer) / 2"},
}


def coords(point):
    return (point.X, point.Y, point.Z)


@pytest.fixture(scope="module")
def plate():
    """40 × 30 × 6 plate with a Ø8 hole through the middle and a Ø4 one lying along Y at x = 12."""
    part = Box(40, 30, 6)
    part -= Cylinder(radius=4, height=10)
    part -= Pos(12, 0, 0) * Rotation(90, 0, 0) * Cylinder(radius=2, height=40)
    return part


# ---------- common/measure.py ----------


def test_thickness_segment_runs_from_face_to_face(plate):
    segment = measure.thickness_segment(plate, (15, 5, 0), Z)
    assert coords(segment.start) == pytest.approx((15, 5, -3))
    assert coords(segment.end) == pytest.approx((15, 5, 3))
    assert segment.length == pytest.approx(measure.thickness(plate, (15, 5, 0), Z))


def test_gap_segment_runs_across_the_void(plate):
    segment = measure.gap_segment(plate, (0, 0, 0), X)
    assert coords(segment.start) == pytest.approx((-4, 0, 0))
    assert coords(segment.end) == pytest.approx((4, 0, 0))
    assert segment.length == pytest.approx(measure.gap(plate, (0, 0, 0), X))


def test_outline_runs_from_the_first_to_the_last_material(plate):
    segment = measure.outline(plate, (0, 0, 0), X)
    assert coords(segment.start) == pytest.approx((-20, 0, 0))
    assert coords(segment.end) == pytest.approx((20, 0, 0))
    with pytest.raises(ValueError):
        measure.outline(plate, (0, 0, 50), X)  # a line that misses the solid


def test_extent_is_the_bounding_box_along_one_axis(plate):
    segment = measure.extent(plate, "Z")
    assert segment.length == pytest.approx(measure.size(plate)[2])
    assert segment.start.Z == pytest.approx(-3) and segment.end.Z == pytest.approx(3)
    moved = measure.extent(plate, "Y", at=(7, 0, 1))  # `at` gives the other two coordinates
    assert (moved.start.X, moved.start.Z) == pytest.approx((7, 1))
    assert (moved.start.Y, moved.end.Y) == pytest.approx((-15, 15))


def test_diameter_segment_lies_across_the_hole(plate):
    hole = measure.hole_at(plate, (0, 0, 0), Z)
    segment = hole.diameter_segment(X)
    assert segment.length == pytest.approx(hole.diameter)
    assert coords(segment.start) == pytest.approx((-4, 0, 0))
    assert coords(segment.end) == pytest.approx((4, 0, 0))
    with pytest.raises(ValueError):
        hole.diameter_segment(Z)  # along the axis it is not a diameter
    lying = measure.hole_at(plate, (12, 0, 0), Y)
    assert lying.diameter_segment(Z).length == pytest.approx(4)


def test_trimmed_moves_each_end_inwards_or_outwards():
    segment = measure.Segment(measure.Vector(0, 0, 0), measure.Vector(0, 0, 10))
    assert segment.trimmed(start=3).length == pytest.approx(7)
    assert segment.trimmed(end=2).length == pytest.approx(8)
    assert segment.trimmed(start=-1, end=-1).length == pytest.approx(12)
    assert coords(segment.trimmed(start=3).start) == pytest.approx((0, 0, 3))


# ---------- common/spec.py ----------


def test_a_segment_gives_the_value_and_the_ends_and_a_number_gives_no_ends(tmp_path):
    folder = tmp_path / "projects" / "demo"
    folder.mkdir(parents=True)
    (folder / "spec_measures.py").write_text(
        "from common.measure import Segment, Vector\n"
        "def modelled(part, shape):\n"
        "    far = Segment(Vector(1, 2, 3), Vector(1, 2, 8.5))\n"
        "    return {'Located': lambda: far, 'Plain': lambda: 2.0, 'Direct': far}\n",
        encoding="utf-8",
    )
    values, ends, error = spec.load_measures("demo", object(), None, root=tmp_path)
    assert error == ""
    assert values == {"Located": 5.5, "Plain": 2.0, "Direct": 5.5}
    assert ends == {"Located": [[1, 2, 3], [1, 2, 8.5]], "Direct": [[1, 2, 3], [1, 2, 8.5]]}
    assert spec.load_modelled("demo", object(), None, root=tmp_path) == (values, "")

    rows = [{"label": name, "specified": None, "tol": None} for name in ("Located", "Plain")]
    by_label = {row["label"]: row for row in spec.compare(rows, values, ends)}
    assert by_label["Located"]["ends"] == [[1, 2, 3], [1, 2, 8.5]]
    assert by_label["Plain"]["ends"] is None
    # Without `ends` (old callers) every row still gets the key, empty.
    assert all(row["ends"] is None for row in spec.compare(rows, values))


@pytest.mark.parametrize("piece", piece_ids())
def test_every_located_row_has_its_ends_at_the_reported_distance(piece, built):
    if not (ROOT / "projects" / piece / "spec_measures.py").is_file():
        pytest.skip("no spec_measures.py")
    module = load_module(piece)
    shape = built(piece)
    rows = spec.dimensions(piece, module, shape)["rows"]
    located = [row for row in rows if row["ends"] is not None]
    assert located, f"{piece}: no measure says where it was taken"
    for row in located:
        start, end = row["ends"]
        assert len(start) == len(end) == 3
        distance = sum((a - b) ** 2 for a, b in zip(start, end, strict=True)) ** 0.5
        assert distance == pytest.approx(row["modelled"], abs=2e-4), row["label"]
    # Both ends are on or in the material (no dimension floats in a hole or in the air).
    solids = shape.solids()
    for row in located:
        for end in row["ends"]:
            point = measure.Vector(*end)
            # OCCT may call a point on a sharp corner outside: the distance settles it.
            assert any(
                solid.is_inside(point, 1e-3) or solid.distance_to(point) <= 1e-3
                for solid in solids
            ), (row["label"], end)
    # A row never has a location without a value.
    assert all(row["modelled"] is not None for row in located)
    # The ones that are a constant or come from several places are not drawn.
    unlocated = {
        row["label"] for row in rows if row["modelled"] is not None and row["ends"] is None
    }
    assert unlocated == NO_LOCATION.get(piece, set())


def test_ends_lie_on_the_solid_of_the_assembly():
    """The ends of a measure taken on one block of an assembly are in assembled coordinates."""
    piece = "lamp-truncated-triangle"
    module = load_module(piece)
    rows = {r["label"]: r for r in spec.dimensions(piece, module, module.build())["rows"]}
    blocks = module.assembly()
    # The top block sits above the other two, so its height starts and ends high up in Z.
    top = rows["Top block height"]["ends"]
    box = blocks["top"].bounding_box()
    assert top[1][2] == pytest.approx(box.max.Z, abs=1e-3)
    assert box.min.Z <= top[0][2] < box.max.Z
    total = rows["Total height"]["ends"]
    assert total[0][2] == pytest.approx(0, abs=1e-3)
    assert total[1][2] == pytest.approx(rows["Total height"]["modelled"], abs=1e-3)


# ---------- catalog output ----------


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    module_spec = importlib.util.spec_from_file_location(f"lc_{name}_loc", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def test_catalog_manifest_carries_the_ends(tmp_path):
    build_catalog = load_script("build_catalog")
    manifest = build_catalog.build_catalog(tmp_path / "site", piece="lotus11-rear-wheel")
    rows = {row["label"]: row for row in manifest["pieces"][0]["dimensions"]["rows"]}
    assert rows["Width"]["ends"] is not None
    assert rows["Axle hole, modelled"]["ends"] is not None
    assert rows["Axle (the part it must grip)"]["ends"] is None  # calliper value, not modelled
    assert (tmp_path / "site" / "manifest.json").is_file()


def test_regeneration_moves_the_ends_with_the_parameters(tmp_path):
    regenerate = load_script("regenerate")
    default = regenerate.regenerate("lotus11-rear-wheel", {}, tmp_path / "default")
    wider = regenerate.regenerate("lotus11-rear-wheel", {"WIDTH": 20.0}, tmp_path / "wider")
    before = {r["label"]: r for r in default["dimensions"]["rows"]}["Width"]
    after = {r["label"]: r for r in wider["dimensions"]["rows"]}["Width"]
    assert after["modelled"] == pytest.approx(20.0, abs=1e-3)
    assert after["ends"] != before["ends"]
    top = after["ends"][1][2] - after["ends"][0][2]
    assert top == pytest.approx(20.0, abs=2e-4)
