---
name: fdm-part-design
description: Design, structure, and verify FDM 3D-printable parts in light-cad (tolerances, printability rules, part script contract, exact B-rep measurement with light_cad/measure.py, and catalog integration). Use when modelling or revising any part under projects/.
---

# FDM Part Design & Verification in light-cad

Follow this workflow whenever creating or modifying a printable part in `projects/`.

## 1. Core Rule: Spec Before Code

- **A part is done when it is printed and measured with calipers, not when the model looks right.**
- Never model before critical dimensions and fits are written and confirmed by the user in
  `projects/<part>/README.md`. Never estimate or invent unmeasured critical dimensions.

## 2. Part Script Contract (`projects/<part>/part.py`)

- Start from `projects/_template/part.py`.
- **Top-level parameters**: declare every design dimension as an uppercase numeric constant with
  `# mm, what it is` on the same line (discovered by the catalog AST parser for
  `POST /api/regenerate`).
- **Tolerances from `light_cad/tolerances.py`**: all clearances and hole compensations come from the
  spec or `light_cad/tolerances.py` (`CLEARANCE_PRESS`, `CLEARANCE_SLIDE`, `CLEARANCE_LOOSE`,
  `HOLE_OVERSIZE`, `SCREW_CLEARANCE_HOLE`, `MIN_WALL`, `MIN_FEATURE`, `MIN_FLOOR`,
  `hole_diameter()`). Never hardcode loose fit offsets inside `build()`, and never edit
  `light_cad/tolerances.py` without calibration probe evidence.
- **Check available stock**: when a part uses bought hardware (screws, inserts, magnets,
  connectors, bearings, electronics) or specifies filament/colour, check `stock.json`
  (`scripts/stock.py list`) and prefer items in stock. Treat `measured: true` dimensions as
  caliper-checked and `measured: false` as nominal/datasheet.
- **Pure `build()`**: `build()` returns the valid solid or `Compound` with zero file or network
  side effects (tests import `build()` directly). Export STEP/STL only under
  `if __name__ == "__main__":` with `light_cad.export.export_all`.
- **Multi-block parts**: define `assembly() -> dict[str, Solid]`, plus optional `VIEW_COLORS`,
  `VIEW_ALPHAS`, and `PRINT_ROTATIONS = {"block": (rx, ry, rz)}` matching the README Printing
  table (used by `light_cad/plate.py` and the catalog viewer).

## 3. FDM Printability Guidelines (Bambu Lab A1, 0.4 mm Nozzle, 0.2 mm Layer)

- **Walls & floors**: keep structural walls `>= MIN_WALL` (1.2 mm, ideally multiples of
  `NOZZLE_DIAMETER` 0.4 mm) and horizontal floors/roofs `>= MIN_FLOOR` (0.8 mm, multiples of
  `LAYER_HEIGHT` 0.2 mm).
- **Bottom edges on the build plate**: prefer a 45-degree `chamfer` over a `fillet` on edges
  touching the plate — fillets create steep initial overhangs and worsen elephant-foot flare.
- **Overhangs & holes**: keep unsupported overhangs `<= 45` degrees from vertical. For vertical
  holes, use `hole_diameter(nominal)` or `SCREW_CLEARANCE_HOLE["M3"]`. For horizontal holes where
  roundness is critical, consider teardrop tops or choosing a better print orientation.
- **Layer orientation & strength**: orient snap-fits, clips, and load-bearing ribs so tension runs
  along XY perimeters rather than pulling layers apart along Z.
- **Don't reinvent standard FDM mechanisms**: before hand-coding snap-fits, dovetails, heat-set
  insert recesses, printable ACME threads, gears, or Gridfinity bins, check the MIT/Apache
  references in `docs/references.md` (`x0pherl/b3dkit`, `kevmasajedi/123DScrew`,
  `build123d/bd_warehouse`, `GarryBGoode/py_gearworks`, `Ruudjhuu/gridfinity_build123d`). Promote
  helpers into `light_cad/` only when repeated across two parts. For a thread or a gear, follow
  the `threads-gears` skill (`bd_warehouse` and `py_gearworks` are already pinned).

## 4. Verification Checklist Before Asking for a Print

1. **Critical-measures test**: create `tests/test_<part_underscored>.py` asserting every critical
   dimension with `light_cad/measure.py` (`size`, `thickness`, `gap`, `thickness_segment`, `gap_segment`,
   `outline`, `holes`, `hole_at`, `Hole.diameter_segment`, `Segment.trimmed`).
2. **Catalog dimensions (`spec_measures.py`)**: when critical measures have concrete 3D
   locations, add `projects/<part>/spec_measures.py` returning `measure.Segment`s keyed by exact
   README row names so the catalog draws dimensions on the 3D model.
3. **Run tests & lint**: `.\.venv\Scripts\python.exe -m pytest -k <part>` and
   `.\.venv\Scripts\ruff.exe check .`.
4. **Inspect renders**: run `.\.venv\Scripts\python.exe scripts\render.py <part>` and read all 4
   PNGs in `artifacts/renders/<part>/` (dashed lines show hidden edges and confirm through-holes).
5. **Check print facts**: run `.\.venv\Scripts\python.exe scripts\print_facts.py <part>` to review
   bed contact, overhangs, thin walls, and holes before running the `print-setup` workflow
   (`/print-setup <part>` in Claude Code).
6. **Log iterations**: record every AI fix in the part README's "AI iterations" table.
