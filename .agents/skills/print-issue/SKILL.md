---
name: print-issue
description: Diagnose a problem with a printed part (fit, warp, layers, stringing, surface, size), propose ranked single-change fixes, and log the lesson in the part README and docs/print-issues.md.
---

# Print Issue Workflow

The user reports a problem with a printed part: `<piece>` (a folder under `projects/`) and a short
description of the symptom. If the piece is missing, ask. It may come with a photo pasted in chat:
look at it. `AGENTS.md` rules apply: docs in English, absolute dates, and a part is done when
printed and measured. Do not guess a measurement and never edit `light_cad/tolerances.py`.

Python here is the repo's venv: `.\.venv\Scripts\python.exe` on Windows, `.venv/bin/python`
elsewhere.

## Steps

1. **Collect facts before diagnosing.** From the README "Prints" and "Print issues" tables,
   `projects/<piece>/print.json`, `PRINT_ROTATIONS` in the part script and `docs/printer.md`,
   fill in what is known. Ask the user, in one short message, for what is missing:
   - Which print: date, material (brand and colour if known), profile, orientation, whether
     supports and a brim were used, whether `print.json` was in effect.
   - What was measured with calipers against what the README says is expected (critical measures).
     A number from the user, or "not measured". Ask for the measurement; do not infer it from a photo.
   - The photo or a description: where on the part, which face, which layer height of the part.
2. **Look up similar issues**: read `docs/print-issues.md`, then search case-insensitively for key
   symptom words across `projects/*/README.md` and read their "Print issues" sections. Also check
   the evidence already in `docs/printer.md` ("Calibration") and `docs/probes/fit-calibration.md`.
3. **Run the facts if geometry may matter**: `.\.venv\Scripts\python.exe scripts\print_facts.py <piece>`
   and `.\.venv\Scripts\python.exe scripts\render.py <piece>`. Check the model against the spec
   with `light_cad/measure.py`. For example, a hole that prints small might be modelled small.
4. **Diagnose by layer of cause, in this order, with the evidence for each** (state what supports
   it and what would rule it out):
   - **(a) Design**: the model or spec is wrong (modelled value differs from the README, a fit
     without clearance, a feature below `MIN_FEATURE`, a wall below `MIN_WALL`, an overhang the
     orientation cannot print).
   - **(b) Orientation or slicer settings**: bad face down, layers across a load, horizontal
     hole, missing brim or supports, wrong layer height or walls, seam on a mating face.
   - **(c) Material or printer state**: wet filament (stringing, popping, rough surface),
     dirty or greasy plate (poor adhesion, warped corners), first layer or flow not calibrated,
     draught, cold room, worn nozzle, cooling too high on PETG.
   - **(d) Tolerance not yet calibrated**: a fit or hole off by a small consistent amount, while
     (a) to (c) are clean. This is evidence for `docs/probes/fit-calibration.md`, not a reason to
     edit `light_cad/tolerances.py`. Say which probe row it feeds.
   Several layers can apply: list them, the most likely first. If the evidence cannot separate
   them, say which one measurement or test print would.
5. **Knowledge base**: for causes and standard fixes read
   `docs/references/fdm-troubleshooting/3D-Printer-Troubleshooting-Guide-Markdown.md` (CC BY 4.0, see
   its `ATTRIBUTION.md`; generic FDM advice, resin sections do not apply). Find the entry by
   searching `^# ` for the section titles, then read only that section. Translate its advice to
   the A1 and Bambu Studio settings (names in `PROCESS_KEYS` of `light_cad/bambu.py`). Cite the
   section name when you use it. If the file is missing, use the
   upstream https://github.com/hyungjungkim/3D-printing-troubleshooting-guide and say so.
6. **Propose fixes ranked by likelihood times cost** (cheap and likely first), **one change at a
   time** so the next print tells which fix worked. Give a table: rank, change, layer (a to d),
   why, cost (minutes or grams). A design change that is cheap to test on a small coupon (a
   `calibration-*` piece or a cut-down part) is better than reprinting a long part.
7. **Wait for the user to agree**, then log it:
   - Add a row to the part README "Print issues" table: date, print, symptom, measured, cause
     (layer a to d), fix tried, result "pending". Create the section from
     `projects/_template/README.md` if the README has none.
   - Add a line to `docs/print-issues.md` only if it is a reusable lesson for other parts.
   - If the fix is a design change, edit the script (parameters at the top, with units, from
     the spec) and add an "AI iterations" row. Fix the README spec if the spec was wrong.
     Then run `.\.venv\Scripts\python.exe -m pytest -k <piece>`.
   - If the fix is a slicer change, update `print.json` and the README "Slicer settings" table by
     the same rules as the `print-setup` skill (allow-listed keys only, strings, a note saying
     why, and `PRINT_ROTATIONS` if the orientation changes). Do not change the base profile.
   - If it is layer (d), add the numbers to the part's README and tell the user they belong in
     the `fit-calibration` results sheet.
8. **When the user later reports the result**, update that row's result (worked, partly,
   failed, with the measurement) and, if the fix generalised, the line in `docs/print-issues.md`.
   A fix is confirmed only by a measured print.

Be brief: the facts, the layer, the ranked table, the one change to try. Do not tell the user
the cause is certain when it is a hypothesis; label it as such.
