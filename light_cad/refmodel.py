"""Read and check 3D reference models (STL, STEP) without a CAD kernel.

The «Nueva pieza» form accepts 3D models as references: the object a new support has to hold,
or a design to take ideas from. The server must check those bytes before writing them, and it
must not run a CAD kernel (build123d/OCP) on files that came from the browser.

This module is the pure-function layer that does the checking, with only the standard library
and numpy:

- `detect_format` sniffs the bytes (binary STL, ASCII STL or STEP framing, nothing else);
- `read_stl` parses a mesh into float64 triangles of shape (n, 3, 3), refusing anything that
  is not an STL, holds no triangle, exceeds MAX_TRIANGLES or has a non-finite coordinate;
- `binary_stl` writes a mesh back as a binary STL (the light-cad header);
- `bounding_box` gives the minimum and maximum corners;
- `check_step` does the cheap STEP sanity checks (framing only, no geometry).

`light_cad/newpiece.py` wires these in; nothing here touches the filesystem.
"""

import re

import numpy as np

MAX_TRIANGLES = 5_000_000

# Wire format of one binary STL record: 12 + 36 + 2 = 50 bytes after the 84-byte preamble.
_STL_RECORD = np.dtype(
    [
        ("normal", "<f4", (3,)),
        ("vertices", "<f4", (9,)),
        ("attribute", "<u2"),
    ]
)
_PREAMBLE = 84  # 80-byte header + little-endian uint32 triangle count
_RECORD_SIZE = 50
_HEADER_NOTE = b"light-cad reference model"
_HEADER_LEN = 80
_BOM = b"\xef\xbb\xbf"
_STEP_HEADER = b"ISO-10303-21;"
_STEP_END = b"END-ISO-10303-21;"
_STEP_TAIL = 4096  # bytes of the tail that must still hold the END marker
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_VERTEX_RE = re.compile(rf"vertex\s+({_NUMBER})\s+({_NUMBER})\s+({_NUMBER})")


def detect_format(raw: bytes) -> str | None:
    """Sniff `raw`: "stl-binary", "stl-ascii", "step", or None for anything else.

    The binary rule wins first and beats a header that starts with `solid`: the length must be
    exactly 84 + 50 * n for the little-endian count n > 0 stored at bytes 80..84. ASCII STL is
    `solid` after leading whitespace (case-insensitive); STEP is `ISO-10303-21;` after an
    optional UTF-8 BOM and leading whitespace.
    """
    if len(raw) >= _PREAMBLE:
        count = int.from_bytes(raw[80:84], "little")
        if count > 0 and len(raw) == _PREAMBLE + _RECORD_SIZE * count:
            return "stl-binary"
    if raw.lstrip()[:5].lower() == b"solid":
        return "stl-ascii"
    without_bom = raw[len(_BOM) :] if raw.startswith(_BOM) else raw
    if without_bom.lstrip().startswith(_STEP_HEADER):
        return "step"
    return None


def read_stl(raw: bytes) -> np.ndarray:
    """Parse `raw` as an STL into float64 triangles of shape (n, 3, 3).

    Raises ValueError when the bytes are not an STL, hold no triangle, exceed MAX_TRIANGLES
    or contain a coordinate that is not finite.
    """
    fmt = detect_format(raw)
    if fmt == "stl-binary":
        count = int.from_bytes(raw[80:84], "little")
        records = np.frombuffer(raw, dtype=_STL_RECORD, offset=_PREAMBLE, count=count)
        triangles = records["vertices"].reshape(count, 3, 3).astype(np.float64)
    elif fmt == "stl-ascii":
        triangles = _read_stl_ascii(raw)
    else:
        raise ValueError("not an STL file")
    if triangles.shape[0] == 0:
        raise ValueError("STL has no triangles")
    if triangles.shape[0] > MAX_TRIANGLES:
        raise ValueError(f"STL has more than {MAX_TRIANGLES} triangles")
    if not np.isfinite(triangles).all():
        raise ValueError("STL has a coordinate that is not finite")
    return triangles


def _read_stl_ascii(raw: bytes) -> np.ndarray:
    """Vertices of an ASCII STL, read line-blind with a number regex."""
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError("STL is not valid ASCII") from exc
    vertices = [(float(x), float(y), float(z)) for x, y, z in _VERTEX_RE.findall(text)]
    if len(vertices) % 3:
        raise ValueError("ASCII STL vertex count is not a multiple of 3")
    return np.array(vertices, dtype=np.float64).reshape(-1, 3, 3)


def binary_stl(triangles: np.ndarray) -> bytes:
    """Encode `triangles` (shape (n, 3, 3)) as a binary STL with the light-cad header.

    Each normal is computed from the vertices with unit length, (0, 0, 0) for a degenerate
    triangle, and the attribute is 0. Reading the result back with `read_stl` gives the same
    vertices as float32.
    """
    data = np.asarray(triangles, dtype=np.float64)
    if data.ndim != 3 or data.shape[1:] != (3, 3):
        raise ValueError("triangles must have shape (n, 3, 3)")
    vertices = data.astype(np.float32)
    records = np.zeros(vertices.shape[0], dtype=_STL_RECORD)
    records["normal"] = _normals(vertices)
    records["vertices"] = vertices.reshape(-1, 9)
    header = _HEADER_NOTE.ljust(_HEADER_LEN, b"\0")
    return header + vertices.shape[0].to_bytes(4, "little") + records.tobytes()


def _normals(vertices: np.ndarray) -> np.ndarray:
    """Unit normal of each triangle; (0, 0, 0) where the triangle is degenerate."""
    corners = vertices.astype(np.float64)
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(cross, axis=1, keepdims=True)
    return np.divide(cross, lengths, out=np.zeros_like(cross), where=lengths > 0)


def bounding_box(
    triangles,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Minimum and maximum corners of the mesh, as plain Python floats."""
    corners = np.asarray(triangles, dtype=np.float64).reshape(-1, 3)
    low = tuple(float(v) for v in corners.min(axis=0))
    high = tuple(float(v) for v in corners.max(axis=0))
    return low, high


def check_step(raw: bytes) -> None:
    """Cheap STEP sanity check: framing only, the geometry is not parsed.

    Raises ValueError unless the bytes look like STEP, hold no NUL byte and carry the
    END-ISO-10303-21; marker inside the last 4096 bytes (trailing whitespace stripped).
    """
    if detect_format(raw) != "step":
        raise ValueError("not a STEP file")
    if b"\0" in raw:
        raise ValueError("STEP file contains a NUL byte")
    if _STEP_END not in raw[-_STEP_TAIL:].rstrip():
        raise ValueError("STEP file does not carry END-ISO-10303-21; at the end")
