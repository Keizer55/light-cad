---
name: build123d
description: Write and debug build123d Python B-rep CAD code in this repo without API hallucinations or OCCT topology errors. Use whenever creating or editing build123d geometry in projects/, light_cad/, or scripts/.
---

# build123d CAD Modeling

Rules and patterns for writing clean, valid `build123d` B-rep Python code in `light-cad`.

## 1. API Source of Truth

- Always consult [references/api.md](references/api.md) (generated from the exact `build123d`
  installed in `.venv`) before guessing parameter names, enum values, or `ShapeList` selector
  signatures.
- Never assume CadQuery API names (`Workplane`, `.cboreHole`, `.cutThruAll`, `.faces(">Z")`) exist
  in `build123d`.

## 2. Algebra Mode vs Builder Mode

- **Prefer Algebra mode** (`Pos(x, y, z) * Rot(rx, ry, rz) * Box(...)`, `+`, `-`, `&`,
  `extrude(...)`) for clean, composable parametric helpers (see
  `projects/lamp-truncated-triangle/part.py`).
- **Use Builder mode** (`with BuildPart() as p:`, `with BuildSketch():`, `with Locations(...):`)
  when laying out patterned sketches or countersunk/counterbored holes on a face. Never mix
  Algebra operators directly onto unfinished builder context objects; extract `p.part` or
  `s.sketch` after exiting the `with` block.
- **Alignment defaults**: `Box`, `Cylinder`, `Rectangle`, and `Circle` default to `Align.CENTER`
  (while `Polygon` defaults to `(Align.NONE, Align.NONE)`); pass `align=` explicitly whenever
  anchoring to an edge, face, or origin.

## 3. Transform Order

- `Pos(x, y, z) * Rot(rx, ry, rz) * shape` applies **right-to-left**: rotate around the local
  origin first, then translate.
- Use `Plane(...)` or `Location((x, y, z), (rx, ry, rz))` when positioning sketches or joints in an
  explicit local coordinate frame.

## 4. Topological Selection (Never Index by Magic Number)

- Never write fragile indices like `part.faces()[3]` or `part.edges()[7]`: OCCT face/edge order
  shifts whenever parameters or booleans change.
- Select geometrically via `ShapeList` helpers:
  - Type: `shape.faces().filter_by(GeomType.CYLINDER)` or `GeomType.PLANE`
  - Direction / axis: `shape.edges().filter_by(Axis.Z)` or `shape.faces().filter_by(Axis.Z)`
  - Ordering: `shape.faces().sort_by(Axis.Z)[-1]` (topmost face) or `sort_by_distance(...)`
  - Range / grouping: `shape.edges().filter_by_position(Axis.Z, z_min, z_max)` or
    `shape.faces().group_by(Axis.Z)[-1]`

## 5. OCCT Boolean & Fillet Pitfalls

- **No coplanar cuts**: when subtracting a hole, slot, or cavity (`a - b`), extend the cutting
  solid by at least `1.0` mm past both outer faces so OCCT does not produce degenerate coplanar
  faces or thin sliver shells.
- **No touching-edge-only unions**: ensure joined features overlap slightly (e.g. a wall anchor or
  `+0.2` mm embed) so `+` fuses into one watertight solid (`len(solid.solids()) == 1`).
- **Fillets & chamfers last**: apply `fillet()` and `chamfer()` after booleans, keep radii
  strictly below half the minimum adjacent wall or edge length, and verify `part.is_valid` and
  `part.volume > 0`.
- **Single solid vs multi-block**: use `+` for one printable body; use `Compound(children=[...])`
  (or return a `{name: solid}` dict from `assembly()`) for separate printed blocks.

## 6. Reference Geometry Imports

- Import reference STEP models with `build123d.import_step`.
- Read reference STL meshes safely with `light_cad.refmodel.read_stl`.

## 7. Keeping This Skill Up to Date

- Whenever `build123d` is upgraded in `requirements.txt`, run:
  `.\.venv\Scripts\python.exe scripts\sync_build123d_skill.py`
  (`tests/test_build123d_skill.py` enforces that `references/api.md` stays in sync).
- For periodic review of upstream community CAD skills and libraries, see `docs/references.md`
  ("Periodic upstream skill review").
