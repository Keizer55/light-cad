---
name: print-setup
description: Propose how to print a part on the Bambu Lab A1 (orientation, supports, slicer settings) from its geometry facts and spec, then record print.json and README settings after user confirmation.
---

# Print Setup Workflow

You are setting up the print of one part on a Bambu Lab A1 (0.4 mm nozzle, PLA or PETG, Bambu
Studio). The part is `<piece>` (a folder name under `projects/`). If it is not specified, list the
folders and ask. `AGENTS.md` rules apply: docs in English, absolute dates, and a part is done when
it is printed and measured, not when it looks right.

## Steps

1. **Read, before proposing anything**: `projects/<piece>/README.md` (critical measures, fits,
   Printing table, material), `docs/printer.md` (what is confirmed and what is a default),
   `light_cad/tolerances.py`, the README's "Print issues" section, and `docs/print-issues.md`.
   If the README has no critical measures, stop and write them with the user first (spec before
   code). Read `PROCESS_KEYS` in `light_cad/bambu.py`: only those keys may go into `print.json`.
2. **Facts**: run `.\.venv\Scripts\python.exe scripts\print_facts.py <piece>` and
   `.\.venv\Scripts\python.exe scripts\render.py <piece>`, then read the 4 PNGs in
   `artifacts/renders/<piece>/` (dashed lines are hidden edges). Use the facts for bed contact,
   overhang area, hole axes, thin walls and tip ratio. Use `light_cad/measure.py` for any number the
   facts do not give. Never invent a measured value.
3. **Decide in this order**: orientation, then supports, then process settings (guidance below).
   Each setting gets a one-line reason tied to a fact or a spec line. Anything that is a default
   or a guess is marked "default" or "guess"; a value only counts as known if it came from the
   user, `docs/printer.md` or a probe.
4. **Present a short table and WAIT.** Columns: setting, value, why, source. Add one line on the
   trade-off that matters most (for example, time against surface quality). Write nothing to disk
   until the user confirms or edits the table.
5. **After confirmation**:
   - Update the README Printing table (orientation, supports, material) and add or update a
     "Slicer settings" table under it: setting, value, why, source (`print-setup YYYY-MM-DD`,
     `/print-setup YYYY-MM-DD`, or `user`).
   - Write `projects/<piece>/print.json`, with only allow-listed keys and string values:
     `{"proposed": "YYYY-MM-DD", "by": "AI (print-setup)", "material": "PLA", "process": {"layer_height": "0.12", ...}, "notes": {"layer_height": "why"}}`.
     It must say the same as the README table.
   - If the orientation changed, update `PRINT_ROTATIONS = {"block": (x, y, z)}` in the part
     script to match the README, and tell the user you did. Those are the only code edits allowed:
     a geometry change (a chamfer, a teardrop hole, a split) is proposed to the user and done
     through the normal design flow, with its "AI iterations" row and tests, not here.
   - If Bambu Studio is installed here, run `.\.venv\Scripts\python.exe scripts\slice.py <piece>`
     and report time and grams. Otherwise give the user the exact command to run on the Windows
     PC, and ask them to paste back time, grams and warnings. Use
     `.\.venv\Scripts\python.exe scripts\plate.py <piece> --open` to check the orientation on the
     bed.
6. **Never edit `light_cad/tolerances.py`** from this workflow. If a value looks wrong, say it is
   evidence for `docs/probes/fit-calibration.md`.
7. The part is not done until it is printed and measured: finish by reminding the user to record
   the print in "Prints" and, if anything is off, to run the `print-issue` workflow
   (`/print-issue <piece>` in Claude Code).

The guidance below is general FDM practice for the A1, not measured on this printer: a value
taken from it is a "default" or a "guess" in the table until a print or a probe confirms it.

Python here is the repo's venv: `.\.venv\Scripts\python.exe` on Windows, `.venv/bin/python`
elsewhere.

## Orientation (decide first)

- Layers are weak in tension between layers. Put the main load, snap arms and thin pegs along the
  layers (lying down), never pulling layers apart.
- A vertical hole is round; a horizontal hole droops at the top and prints oval or teardrop. Put
  critical holes (press fits, axles, screws) vertical. If one must be horizontal, say the sag is
  expected and prefer a teardrop or a bridged flat top over supports.
- Maximise bed contact and prefer a large flat face down. A tip ratio or contact ratio flagged by
  `print_facts` means a brim or a different face down.
- Minimise overhang beyond 45 degrees. Beyond 60 degrees plan supports; beyond 80 degrees
  (almost flat) that is a bridge, check its span in the facts.
- Dimensions that must match a mating part are most reliable in XY, where the nozzle path
  controls them. In Z they depend on the layer height, so pick a layer height that divides the
  critical Z dimension (for example, 0.12 into 3.0 mm, 0.2 into 4.0 mm).
- The face on the bed is the best surface (smooth or textured PEI, whichever `docs/printer.md`
  says) and has the first-layer squash: do not put a fit or a visible face there if another
  face can take it.

## Supports

- Prefer none: re-orient, add a chamfer (45 degrees is self-supporting) or split the part.
- If needed: tree supports (organic) leave less scar; "build plate only" avoids scars inside
  cavities. Supports touching a mating face or a hole leave scars that change the fit: sand
  or ream afterwards, and say so in the table.
- Bridges up to about 10 mm print fine on the A1; over about 20 mm they sag. A horizontal hole
  under 4 mm usually needs no support.

## Process settings (A1, 0.4 mm nozzle)

- **Layer height**: 0.20 for most parts; 0.12 for small threads, fine detail, curved surfaces,
  or fits that depend on Z; 0.28 only for large hidden or draft parts. Taller than 0.28 is
  not worth it with a 0.4 mm nozzle. The tolerances were set at `LAYER_HEIGHT` in
  `light_cad/tolerances.py`; a different layer height means the calibration may not apply, say so.
- **Walls** (`wall_loops`): 3 matches `MIN_WALL` (1.2 mm). Press fits, snap arms, screw
  bosses and small shafts: 4 walls and more. Thin features under 0.8 mm (`MIN_FEATURE`) will
  merge or vanish: warn rather than set the slicer to fix them (`detect_thin_wall`).
- **Top and bottom shells**: 4 layers at 0.2 (0.8 mm, `MIN_FLOOR`); 6 at 0.12.
  Translucent or light-diffusing parts need more walls and more infill, not less.
- **Infill**: 15 percent gyroid or grid for display parts, 25 to 40 for loaded parts. Walls
  carry the load more than infill does.
- **First layer and elephant foot**: the squashed first layer swells the base outwards. For parts
  with a fit near the bed (lids, plugs) use `elefant_foot_compensation` (set only a value
  you measured; otherwise leave the profile value and propose a 0.4 to 0.6 mm chamfer on the bottom
  edge of the model, as a design change). Bambu spelling: `elefant_foot_compensation`.
- **Brim**: use `brim_type` "outer_only" with `brim_width` 5 to 8 for tall, thin or small-contact
  parts (tip ratio flagged) and for PETG or large flat parts that warp. Remove carefully
  from fits.
- **Seam**: `seam_position` "back" or "aligned" away from mating faces, holes and
  anything visible. A seam on a press-fit surface raises a small bump.
- **Hole compensation**: `xy_hole_compensation` and `xy_contour_compensation` stay at the
  profile value unless the calibration probe measured them; holes are already oversized in the
  model by `HOLE_OVERSIZE`, and doing both double-counts.
- **PLA**: nozzle around the profile value, bed 55 to 60, part fan on. Warps little. Creeps
  above about 55 degrees C, so lamps and hot places need PETG.
- **PETG**: 5 to 10 degrees hotter than PLA, bed 70 to 80, part fan low (30 to 50 percent).
  It strings: dry it, add retraction tests, avoid long travel over open gaps. It sticks hard to
  smooth PEI (use glue stick as a release on smooth PEI only). It shrinks more and is slightly
  less precise in fits than PLA: calibration for PETG is a separate pass (`docs/printer.md`).
- Speed: slow `outer_wall_speed` (for example 60 to 100 mm/s) on fits and visible faces,
  and `initial_layer_speed` (for example 30 to 50 mm/s) for small contact. Treat as guesses
  until a print shows otherwise.

Keep the proposal short. Do not repeat this guidance to the user: apply it.
