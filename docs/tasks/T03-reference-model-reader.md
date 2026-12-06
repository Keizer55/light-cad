# T03 · Read and check 3D reference models (STL, STEP)

The «Nueva pieza» form will accept 3D models as references (the object a new support has to
hold, or a design to take ideas from). The server must check those files before writing them,
without running a CAD kernel on bytes from the browser. This task adds the pure functions that do
that; Claude wires them into `common/newpiece.py` afterwards.

## Do

1. Create `common/refmodel.py` (module docstring in English explaining the above). Only the
   standard library and `numpy` (already installed). **Do not import build123d or OCP.**
   - `MAX_TRIANGLES = 5_000_000`.
   - `detect_format(raw: bytes) -> str | None`: `"stl-binary"` when `len(raw) >= 84` and
     `len(raw) == 84 + 50 * n`, where `n` is the little-endian uint32 at bytes 80..84 and `n > 0`
     (this rule wins even if the header starts with `solid`); else `"stl-ascii"` when the bytes,
     after leading ASCII whitespace, start with `solid` (case-insensitive); else `"step"` when,
     after an optional UTF-8 BOM and leading whitespace, they start with `ISO-10303-21;`; else
     `None`.
   - `read_stl(raw: bytes) -> numpy.ndarray`: triangles as float64 with shape `(n, 3, 3)`
     (triangle, vertex, xyz). Binary: read with `numpy.frombuffer` and a structured dtype
     (`<f4` normal ×3, `<f4` vertices ×9, `<u2` attribute). ASCII: decode as ASCII (a decode
     error is a `ValueError`), take every `vertex x y z` with a regex that accepts signs,
     decimals and exponents; the vertex count must be a multiple of 3. Raise `ValueError` with a
     short English message when: the format is not STL, there are 0 triangles, more than
     `MAX_TRIANGLES`, or any coordinate is not finite.
   - `binary_stl(triangles: numpy.ndarray) -> bytes`: a binary STL with the 80-byte header
     `b"light-cad reference model"` padded with zero bytes, each normal computed from the
     vertices (unit length; `(0, 0, 0)` for a degenerate triangle) and attribute 0. Reading the
     output back with `read_stl` gives the same vertices as float32.
   - `bounding_box(triangles) -> tuple[tuple[float, float, float], tuple[float, float, float]]`:
     the minimum and maximum corners, as plain Python floats.
   - `check_step(raw: bytes) -> None`: `ValueError` unless `detect_format(raw) == "step"`, the
     bytes hold no NUL byte, and `END-ISO-10303-21;` appears in the last 4096 bytes (after
     stripping trailing whitespace). It does not parse the geometry.
2. Create `tests/test_refmodel.py`: build every input in the test (no fixture files): a binary
   STL of a 10 × 20 × 30 mm box (12 triangles) written with `binary_stl`; the same box as ASCII
   text; a binary STL whose header starts with `solid`; ASCII with exponents and negative
   numbers; a minimal valid STEP (header line, `HEADER;`/`ENDSEC;`/`DATA;`/`ENDSEC;`,
   `END-ISO-10303-21;`). Cover every `ValueError` case above, a truncated binary STL (length
   not `84 + 50n`, not starting with `solid` → `detect_format` is `None`), NaN coordinates,
   `detect_format` on PNG and ZIP magic bytes, and the round trip `binary_stl` → `read_stl`.
   Tests write nothing to disk.

## Allowed files

`common/refmodel.py` (new), `tests/test_refmodel.py` (new), this task file. **Do not touch**
`common/newpiece.py`, `scripts/serve_catalog.py`, `web/`, `requirements*.txt` or any other file.

## Acceptance

- `.\.venv\Scripts\python.exe -m pytest tests/test_refmodel.py` passes, and the whole suite
  still passes (`.\.venv\Scripts\python.exe -m pytest`).
- `.\.venv\Scripts\ruff.exe check .` passes.
- `common/refmodel.py` imports nothing outside the standard library and `numpy`.

## Result

**Files touched**: `common/refmodel.py` (new), `tests/test_refmodel.py` (new), this file.

**Checked**: `pytest tests/test_refmodel.py` → 31 passed (binary/ASCII box, `solid`-headed
binary, exponents and negatives, minimal STEP with and without BOM, every `ValueError` of the
task, truncated/PNG/ZIP detection, `binary_stl` → `read_stl` round trip, normals, bounding box,
`check_step`'s 4096-byte tail window). `ruff check common/refmodel.py tests/test_refmodel.py`
→ clean; the module imports only `re` + `numpy` (stdlib). Full suite: 524 passed, 10 failed.

**Doubtful**: the 10 failures are all `tests/test_newpiece.py::test_hostile_text_*`, which
expect a README without the `## Reference models` heading that the working tree's
`common/newpiece.py` now emits unconditionally (line 533); both files are WIP of the main
session and on this task's forbidden list, so untouched — the WIP test that imports
`common.refmodel.binary_stl` passes. Likewise `ruff check .` reports 3 pre-existing E501 in
`docs/branding/hero-wip/build_branding.py`, present at HEAD and outside the allowed files.
Minor judgements: ASCII `vertex` matching is case-sensitive (the task only case-folds `solid`),
NaN is reachable only via the binary path (the number regex does not accept `nan`), and the
`MAX_TRIANGLES` test patches the constant with `monkeypatch` instead of building 5_000_000
triangles.
