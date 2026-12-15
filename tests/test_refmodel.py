"""light_cad/refmodel.py: reading and checking 3D reference models (STL, STEP).

Every input is built inside the test (no fixture files) and nothing is written to disk.
"""

import numpy as np
import pytest

from light_cad import refmodel
from light_cad.refmodel import (
    binary_stl,
    bounding_box,
    check_step,
    detect_format,
    read_stl,
)

# The wire format, re-declared here on purpose: the tests must not trust the module's dtype.
STL_RECORD = np.dtype(
    [
        ("normal", "<f4", (3,)),
        ("vertices", "<f4", (9,)),
        ("attribute", "<u2"),
    ]
)


def box_triangles(dx=10.0, dy=20.0, dz=30.0) -> np.ndarray:
    """The 12 triangles of the box (0,0,0)..(dx,dy,dz), two per face, wound outwards."""
    v000 = (0.0, 0.0, 0.0)
    v100 = (dx, 0.0, 0.0)
    v110 = (dx, dy, 0.0)
    v010 = (0.0, dy, 0.0)
    v001 = (0.0, 0.0, dz)
    v101 = (dx, 0.0, dz)
    v111 = (dx, dy, dz)
    v011 = (0.0, dy, dz)
    return np.array(
        [
            [v000, v010, v110],  # bottom, normal -z
            [v000, v110, v100],
            [v001, v101, v111],  # top, normal +z
            [v001, v111, v011],
            [v000, v100, v101],  # front, normal -y
            [v000, v101, v001],
            [v010, v011, v111],  # back, normal +y
            [v010, v111, v110],
            [v000, v001, v011],  # left, normal -x
            [v000, v011, v010],
            [v100, v110, v111],  # right, normal +x
            [v100, v111, v101],
        ],
        dtype=np.float64,
    )


def ascii_stl(triangles: np.ndarray, name="part") -> bytes:
    """The mesh as ASCII STL text (normals left at zero: readers ignore them)."""
    lines = [f"solid {name}"]
    for tri in triangles:
        lines.append("  facet normal 0 0 0")
        lines.append("    outer loop")
        for x, y, z in tri:
            lines.append(f"      vertex {x} {y} {z}")
        lines.append("    endloop")
        lines.append("  endfacet")
    lines.append(f"endsolid {name}")
    return ("\n".join(lines) + "\n").encode("ascii")


def minimal_step() -> bytes:
    """The smallest file that passes `check_step` (framing only, no real entities)."""
    return (
        "ISO-10303-21;\n"
        "HEADER;\n"
        "FILE_DESCRIPTION(('reference model'),'2;1');\n"
        "FILE_NAME('box.step','',(''),(''),'','','');\n"
        "FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\n"
        "ENDSEC;\n"
        "DATA;\n"
        "ENDSEC;\n"
        "END-ISO-10303-21;\n"
    ).encode("ascii")


# ---------- detect_format ----------


def test_detect_binary_stl():
    assert detect_format(binary_stl(box_triangles())) == "stl-binary"


def test_detect_binary_stl_beats_solid_header():
    raw = binary_stl(box_triangles())
    sneaky = b"solid sneaky".ljust(80, b"\0") + raw[80:]
    assert detect_format(sneaky) == "stl-binary"


def test_detect_ascii_stl():
    assert detect_format(ascii_stl(box_triangles())) == "stl-ascii"


def test_detect_ascii_stl_ignores_leading_whitespace_and_case():
    assert detect_format(b"\n\t  SoLiD whatever\n") == "stl-ascii"


def test_detect_step():
    assert detect_format(minimal_step()) == "step"


def test_detect_step_after_bom_and_whitespace():
    assert detect_format(b"\xef\xbb\xbf\n   " + minimal_step()) == "step"


def test_detect_truncated_binary_stl_is_none():
    cut = binary_stl(box_triangles())[:-3]
    assert not cut.startswith(b"solid")
    assert detect_format(cut) is None


def test_detect_zero_triangle_count_is_none():
    assert detect_format(b"\0" * 80 + (0).to_bytes(4, "little")) is None


def test_detect_unknown_bytes_is_none():
    assert detect_format(b"") is None
    assert detect_format(b"\x89PNG\r\n\x1a\nnot really a png") is None
    assert detect_format(b"PK\x03\x04not really a zip") is None


# ---------- read_stl ----------


def test_read_binary_box():
    triangles = read_stl(binary_stl(box_triangles()))
    assert triangles.shape == (12, 3, 3)
    assert triangles.dtype == np.float64
    np.testing.assert_array_equal(triangles, box_triangles().astype(np.float32))


def test_read_ascii_box():
    triangles = read_stl(ascii_stl(box_triangles()))
    assert triangles.shape == (12, 3, 3)
    np.testing.assert_array_equal(triangles, box_triangles())


def test_read_ascii_with_exponents_and_negative_numbers():
    raw = (
        b"solid exponents\n"
        b"  facet normal 0 0 0\n"
        b"    outer loop\n"
        b"      vertex -1.5e1 2.0E-1 +3.\n"
        b"      vertex 0e0 -0. .5\n"
        b"      vertex 1e+2 -2.5E1 1E3\n"
        b"    endloop\n"
        b"  endfacet\n"
        b"endsolid exponents\n"
    )
    triangles = read_stl(raw)
    assert triangles.shape == (1, 3, 3)
    expected = np.array(
        [[-15.0, 0.2, 3.0], [0.0, -0.0, 0.5], [100.0, -25.0, 1000.0]],
        dtype=np.float64,
    )
    np.testing.assert_array_equal(triangles[0], expected)


def test_read_stl_rejects_non_stl():
    with pytest.raises(ValueError, match="not an STL"):
        read_stl(b"just some text, no model")
    with pytest.raises(ValueError, match="not an STL"):
        read_stl(minimal_step())


def test_read_stl_rejects_zero_triangles():
    with pytest.raises(ValueError, match="no triangles"):
        read_stl(b"solid empty\nendsolid empty\n")


def test_read_stl_rejects_too_many_triangles(monkeypatch):
    monkeypatch.setattr(refmodel, "MAX_TRIANGLES", 2)
    with pytest.raises(ValueError, match="more than 2"):
        read_stl(ascii_stl(box_triangles()))


def test_read_stl_rejects_non_finite_coordinates():
    raw = binary_stl(np.array([[[np.nan, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]]))
    with pytest.raises(ValueError, match="finite"):
        read_stl(raw)


def test_read_stl_rejects_non_ascii_bytes():
    with pytest.raises(ValueError, match="ASCII"):
        read_stl(b"solid bad\n  vertex \xff 0 0\nendsolid bad\n")


def test_read_stl_rejects_vertex_count_not_multiple_of_three():
    raw = (
        b"solid four\n"
        b"  vertex 0 0 0\n"
        b"  vertex 1 0 0\n"
        b"  vertex 1 1 0\n"
        b"  vertex 0 1 0\n"
        b"endsolid four\n"
    )
    with pytest.raises(ValueError, match="multiple of 3"):
        read_stl(raw)


# ---------- binary_stl ----------


def test_binary_stl_layout():
    raw = binary_stl(box_triangles())
    assert raw[:80] == b"light-cad reference model".ljust(80, b"\0")
    assert raw[80:84] == (12).to_bytes(4, "little")
    assert len(raw) == 84 + 50 * 12
    records = np.frombuffer(raw, dtype=STL_RECORD, offset=84)
    assert records.shape == (12,)
    assert (records["attribute"] == 0).all()


def test_binary_stl_normals_are_unit_and_outward():
    records = np.frombuffer(binary_stl(box_triangles()), dtype=STL_RECORD, offset=84)
    normals = records["normal"].astype(np.float64)
    np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.0)
    np.testing.assert_allclose(normals[0], [0.0, 0.0, -1.0])  # bottom face
    np.testing.assert_allclose(normals[2], [0.0, 0.0, 1.0])  # top face


def test_binary_stl_degenerate_triangle_has_zero_normal():
    records = np.frombuffer(binary_stl(np.zeros((1, 3, 3))), dtype=STL_RECORD, offset=84)
    np.testing.assert_array_equal(records["normal"][0], [0.0, 0.0, 0.0])


def test_binary_stl_round_trip():
    box = box_triangles()
    back = read_stl(binary_stl(box))
    np.testing.assert_array_equal(back, box.astype(np.float32).astype(np.float64))


def test_binary_stl_rejects_wrong_shape():
    with pytest.raises(ValueError, match="shape"):
        binary_stl(np.zeros((4, 3)))


# ---------- bounding_box ----------


def test_bounding_box_of_box():
    low, high = bounding_box(box_triangles())
    assert low == (0.0, 0.0, 0.0)
    assert high == (10.0, 20.0, 30.0)
    assert all(isinstance(v, float) for v in low + high)


def test_bounding_box_of_shifted_mesh():
    shifted = box_triangles() + np.array([-1.0, 2.0, 3.0])
    assert bounding_box(shifted) == ((-1.0, 2.0, 3.0), (9.0, 22.0, 33.0))


# ---------- check_step ----------


def test_check_step_accepts_minimal_file():
    assert check_step(minimal_step()) is None


def test_check_step_accepts_bom_and_trailing_whitespace():
    assert check_step(b"\xef\xbb\xbf" + minimal_step() + b"\r\n\n  ") is None


def test_check_step_rejects_non_step():
    with pytest.raises(ValueError, match="not a STEP"):
        check_step(binary_stl(box_triangles()))


def test_check_step_rejects_nul_byte():
    raw = minimal_step().replace(b"DATA;", b"DA\x00A;")
    with pytest.raises(ValueError, match="NUL"):
        check_step(raw)


def test_check_step_rejects_missing_end_marker():
    raw = minimal_step().replace(b"END-ISO-10303-21;", b"")
    with pytest.raises(ValueError, match="END-ISO"):
        check_step(raw)


def test_check_step_rejects_end_marker_outside_the_tail():
    raw = minimal_step() + b"junk after the end marker " * 300  # more than 4096 bytes
    assert b"END-ISO-10303-21;" in raw
    with pytest.raises(ValueError, match="END-ISO"):
        check_step(raw)
