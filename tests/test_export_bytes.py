"""Export to bytes (light_cad/export.py export_part/export_bytes).

Format structure, options, multi-block names, determinism and temp cleanup.
Nothing is written outside tmp_path.
"""

import json
import struct

import pytest

pytest.importorskip("build123d")
pytest.importorskip("numpy")

from build123d import Box, Cylinder, Pos  # noqa: E402

import light_cad  # noqa: E402
from light_cad.export import export_bytes, export_part  # noqa: E402
from light_cad.parts import Assembly, RequestError  # noqa: E402

PART = '''"""A tiny part for the export tests."""

from build123d import Box

LENGTH = 20.0  # mm, length (X axis) [5..60; step 1]


def build():
    return Box(LENGTH, 10, 5)
'''


@pytest.fixture
def parts_dir(tmp_path):
    folder = tmp_path / "my_parts"
    (folder / "zz-export-probe").mkdir(parents=True)
    (folder / "zz-export-probe" / "probe.py").write_text(PART, encoding="utf-8")
    return folder


def _triangles(stl: bytes) -> int:
    return struct.unpack("<I", stl[80:84])[0]


def test_stl_binary_structure_and_metadata():
    result = export_part(Box(20, 10, 5) - Cylinder(2, 6), "stl")
    assert result["format"] == "stl"
    assert result["media_type"] == "model/stl"
    assert result["filename"] == "part.stl"
    assert result["piece"] is None and result["fingerprint"] is None
    assert result["blocks"] == ["part"]
    data = result["data"]
    assert result["size_bytes"] == len(data) == 84 + 50 * _triangles(data)
    assert _triangles(data) > 12  # the hole is meshed, not just the box


def test_stl_ascii_and_tolerance_effect():
    shape = Cylinder(10, 20)
    ascii_stl = export_bytes(shape, "stl", ascii_format=True)
    assert ascii_stl.startswith(b"solid") and b"facet normal" in ascii_stl
    coarse = export_bytes(shape, "stl", tolerance=1.0, angular_tolerance=0.5)
    fine = export_bytes(shape, "stl", tolerance=0.01, angular_tolerance=0.05)
    assert _triangles(coarse) < _triangles(fine)


def test_step_structure_unit_and_timestamp():
    data = export_bytes(Box(10, 10, 5), "step")
    text = data.decode()
    assert text.startswith("ISO-10303-21;")
    assert "FILE_NAME('part','1970-01-01T00:00:00'" in text
    assert text.rstrip().endswith("END-ISO-10303-21;")
    stamped = export_bytes(Box(10, 10, 5), ".STP", timestamp="2026-12-18T10:00:00")
    assert "'2026-12-18T10:00:00'" in stamped.decode()
    inches = export_bytes(Box(10, 10, 5), "step", unit="in").decode()
    # `unit` declares the shape's coordinates: 5 (inches) is written as 127 mm.
    assert "(-127.,-127.,-63.5)" in inches


def test_glb_structure_and_tolerance_effect():
    result = export_part(Cylinder(10, 20), "glb")
    data = result["data"]
    assert result["media_type"] == "model/gltf-binary"
    magic, version, length = struct.unpack("<III", data[:12])
    assert (magic, version, length) == (0x46546C67, 2, len(data))  # glTF, v2
    chunk_len, chunk_type = struct.unpack("<II", data[12:20])
    assert chunk_type == 0x4E4F534A  # JSON
    document = json.loads(data[20 : 20 + chunk_len])
    assert document["asset"]["version"] == "2.0" and document["meshes"]
    coarse = export_bytes(Cylinder(10, 20), "glb", tolerance=1.0, angular_tolerance=0.5)
    assert len(coarse) < len(data)


def test_multi_block_names_kept_except_stl():
    blocks = {"alpha": Box(5, 5, 5), "beta": Pos(10, 0, 0) * Box(5, 5, 5)}
    step = export_bytes(blocks, "step").decode()
    assert "PRODUCT('alpha'" in step and "PRODUCT('beta'" in step
    glb = export_bytes(Assembly(shapes=blocks), "glb")
    chunk_len = struct.unpack("<I", glb[12:16])[0]
    names = [n.get("name") for n in json.loads(glb[20 : 20 + chunk_len])["nodes"]]
    assert "alpha" in names and "beta" in names
    stl = export_bytes(blocks, "stl")
    assert _triangles(stl) == 24  # two boxes merged into one mesh
    assert blocks["alpha"].label == ""  # caller's shapes are not mutated


def test_piece_with_params_and_fingerprint(parts_dir):
    result = export_part("zz-export-probe", "stl", {"LENGTH": 30}, projects_dir=parts_dir)
    assert result["filename"] == "zz-export-probe.stl"
    assert result["params"] == {"LENGTH": 30}
    assert result["fingerprint"] == result["identity"]["fingerprint"]
    assert result["fingerprint"] == light_cad.build_fingerprint(
        "zz-export-probe", {"LENGTH": 30}, projects_dir=parts_dir
    )
    default = export_part("zz-export-probe", "stl", projects_dir=parts_dir)
    assert default["fingerprint"] != result["fingerprint"]


def test_deterministic_bytes():
    shape = Box(20, 10, 5) - Cylinder(2, 6)
    for fmt in ("stl", "step", "glb"):
        assert export_bytes(shape, fmt) == export_bytes(shape, fmt)


def test_no_temp_files_left_behind(tmp_path, monkeypatch):
    for var in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(var, str(tmp_path))
    export_bytes(Box(10, 10, 5), "step")
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(RequestError):
        export_bytes(Box(10, 10, 5), "obj")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("format", "options"),
    [
        ("obj", {}),
        ("3mf", {}),
        ("gltf", {}),
        ("step", {"ascii_format": True}),
        ("step", {"tolerance": 0.1}),
        ("glb", {"ascii_format": True}),
        ("stl", {"unit": "in"}),
        ("stl", {"timestamp": "2026-12-18T10:00:00"}),
        ("stl", {"tolerance": 0}),
        ("stl", {"tolerance": float("nan")}),
        ("glb", {"angular_tolerance": -0.1}),
        ("step", {"unit": "furlong"}),
        ("step", {"timestamp": "not-a-date"}),
    ],
)
def test_invalid_format_or_options_refused(format, options):
    with pytest.raises(RequestError):
        export_bytes(Box(10, 10, 5), format, **options)


def test_bad_targets():
    with pytest.raises(RequestError):
        export_bytes({}, "stl")
    with pytest.raises(TypeError):
        export_bytes(42, "stl")
    with pytest.raises(ValueError, match="params only apply"):
        export_bytes(Box(10, 10, 5), "stl", {"LENGTH": 30})
    with pytest.raises(TypeError, match="not a shape"):
        export_bytes({"alpha": "nope"}, "stl")


ASSEMBLY = """
from build123d import Box, Pos


def assembly():
    return {"base": Box(10, 10, 5), "top": Pos(0, 0, 20) * Box(4, 4, 4)}


def build():
    return assembly()["base"] + assembly()["top"]
"""


@pytest.fixture
def assembly_dir(tmp_path):
    folder = tmp_path / "my_parts"
    (folder / "zz-blocks-probe").mkdir(parents=True)
    (folder / "zz-blocks-probe" / "probe.py").write_text(ASSEMBLY, encoding="utf-8")
    return folder


def test_one_block_of_a_piece(assembly_dir):
    def export(**kwargs):
        return export_part("zz-blocks-probe", "stl", projects_dir=assembly_dir, **kwargs)

    whole, top = export(), export(block="top")
    assert whole["blocks"] == ["base", "top"] and top["blocks"] == ["top"]
    assert top["size_bytes"] < whole["size_bytes"]
    # That shape alone, where it sits in the assembly (not moved to the origin).
    assert top["data"] == export_bytes(Pos(0, 0, 20) * Box(4, 4, 4), "stl")
    assert top["identity"] == whole["identity"]
    assert export(block=None)["data"] == whole["data"]


@pytest.mark.parametrize("block", ["nope", "", ["top"], 1])
def test_unknown_block_lists_the_valid_names(assembly_dir, block):
    with pytest.raises(RequestError, match="unknown block .* use one of base, top"):
        export_part("zz-blocks-probe", "stl", projects_dir=assembly_dir, block=block)
