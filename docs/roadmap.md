# Roadmap — `light-cad`

> Phases, in order. Each one ends in something that can be used or measured, not in a set of
> finished files.
>
> The closing criterion of each phase is checked by running something or with calipers on a
> printed part. If it cannot be checked that way, it is not a criterion.
>
> This document is the plan. **What is done today** lives in [status.md](status.md); when a phase
> is closed, both are updated in the same commit.

## Sequencing principles

Why this order and not another. These five decide everything else:

1. **Verify before generating.** Before asking an LLM to design, the repo has to be able to say by
   itself whether a part is valid (it builds a solid, it measures what it should) and let the agent
   *see* it. If every iteration needs me to open a viewer to look, the AI workflow is no faster
   than Fusion and the phase 4 comparison measures nothing.
2. **Calibrate before designing fits.** A part that does not fit can fail because of the design or
   because of the printer. Without the real clearances of *my* printer in `light_cad/tolerances.py`,
   there is no way to know which of the two failed, and the AI probe would measure noise. *(As of
   2026-12-09, completing the full 3-coupon calibration is optional rather than a hard gate to
   phase 3; see Phase 2 and [decisions.md](decisions.md).)*
3. **The specification is the prompt and the acceptance criterion.** Each part starts with a
   README with its critical measures and fits. It is what is given to the LLM and what is measured
   with the calipers. Without it, "it did it well" is an opinion.
4. **Real parts before comparisons.** The comparison of approaches (phase 4) uses the
   specifications of parts that have already been printed and are in use (phase 3), not demos
   invented for the occasion.
5. **`light_cad/` grows by extraction.** A utility enters `light_cad/` when two parts repeat it, not
   before. The library comes out of the parts, not the other way round.

---

## Phase 0 — Repo base · **done** (2026-10-23)

build123d 0.13 environment with Python 3.14, `light_cad/export.py` (STEP + STL),
`light_cad/tolerances.py` (FDM starting values, uncalibrated) and the example part
`projects/example-box/`.

**Closed when:** `python projects\example-box\box.py` generates `example-box.step` and
`example-box.stl`. Verified on 2026-10-23 (commit `2ef32a3`).

---

## Phase 1 — Standard and automatic verification · **done** (2026-10-23 → 2026-10-30)

The repo checks itself, and the agent can see what it designs.

### What I can do when it is finished

Ask Claude for a part and have it be the one that detects that it does not build, that it measures
wrong or that it has an odd shape, without me opening anything until it is worth printing.

### What it includes

| Item | Note |
| --- | --- |
| Structure of the standard | README, CLAUDE.md, `docs/` (status, roadmap, decisions, probes), security, tests. **Done on 2026-10-23** |
| Part tests | `tests/test_projects.py`: each script in `projects/` builds a valid solid with positive volume. **Done on 2026-10-24**: 8 passed |
| Lint | ruff configured in `pyproject.toml`; `ruff check .` clean. **Done on 2026-10-24** |
| Secret scanning | `pre-commit install` and `gitleaks git` of the history: 0 findings. **Done on 2026-10-24** |
| First security audit | `/security-audit light-cad`. **Done on 2026-10-24**: 2 low, fixed |
| Viewer | `ocp_viewer` pinned in `requirements.txt`, `.claude/launch.json` to open it in the preview panel and `scripts/view.py <part>` to send a part to the browser. **Done on 2026-10-25**: verified with a real browser (headless Chrome): the part is seen with its hole and its chamfer and rotates with the drag; the `launch.json` command brings the viewer up at `127.0.0.1:3939` |
| Local web catalog | `scripts/build_catalog.py` generates the static site in `artifacts/web/` (GLB per block, renders, anatomies, docs) and `scripts/serve_catalog.py` serves it over localhost: SPA with a grid of parts, 3D viewer with explode and toggles, STL/STEP downloads and documents. **Done on 2026-10-26**: verified with a real browser (13 checks, screenshots in `artifacts/verify/catalog/`) **Extended on 2026-11-04**: editable parameters that regenerate the model (`POST /api/regenerate`, subprocess, validated), modelled/specified critical measures, print log per part and a search box with filters; verified with a real browser. |
| Render for the agent | `scripts/render.py <part>`: isometric, front, top and side views as PNG in `artifacts/renders/<part>/`, which Claude can read. The method is decided with the probe [`agent-render`](probes/agent-render.md). **Done on 2026-10-24**: projected edges + Pillow; the `example-box` PNG are identical to those the blind agent of the probe described correctly |
| Measurement check | A helper in `tests/` (or `light_cad/`) to assert critical measures (`bounding_box`, diameters, positions) from each part's test. **Done on 2026-10-30**: `light_cad/measure.py` (`size`, `thickness`, `gap`, `holes`, `hole_at`), used by the tests of `example-box` and the lamp |
| Part template | `projects/_template/`. **Done on 2026-10-23** |

### What it does NOT include, on purpose

No new part, no calibration, no external service.

**Closed when:** `pytest` passes building all the parts; `ruff check .` comes out clean; pre-commit
is installed; `python scripts/render.py example-box` leaves four PNG that Claude reads and
describes correctly (centred hole, chamfer on the edges); and there is a security audit with no
high findings. Verified on 2026-10-30 (detail in [status.md](status.md)).

---

## Phase 2 — Calibrate my printer · optional (in progress since 2026-11-04)

The tolerances in `light_cad/tolerances.py` stop being textbook values.

What can be done without a printer is done (2026-11-04): the three test pieces modelled and with
tests, and the probe criterion written with its values. **Marked optional on 2026-12-09**: partial
calibration is already done and current printed parts are coming out well, so phase 3 can start
without waiting for the full 3-coupon probe run; the full calibration remains ready if fit issues
show up later.

### What it includes

| Item | Note |
| --- | --- |
| Printer sheet | `docs/printer.md`: model, nozzle, materials, slicer and profile. **Started on 2026-10-30** (Bambu Lab A1 and factory values); on 2026-11-04 the user added Bambu Studio and the materials PLA or PETG (PETG with its own row). Missing brand and colour of the filament, plate, slicer version, profile and installed nozzle, **from the user** |
| Hole gauge | `projects/calibration-holes/`: vertical and horizontal holes from 2 to 10 mm, each one labelled with its nominal. **Modelled on 2026-11-04**; it still has to be printed and measured |
| Clearance test piece | `projects/calibration-clearance/`: 9 pins and sockets with a clearance of 0.10 to 0.50 mm per side, in steps of 0.05. **Modelled on 2026-11-04**; it still has to be printed and measured. (`projects/calibration-fit/` is another part: axle holes from 1.0 to 2.0 mm, printed and measured on 2026-11-01; see [decisions.md](decisions.md)) |
| Minimum wall and detail | `projects/calibration-walls/`: a strip with walls and reliefs from 0.4 to 2 mm. **Modelled on 2026-11-04**; it still has to be printed and measured |
| Probe | [`fit-calibration`](probes/fit-calibration.md): it is printed, measured with calipers and each value is decided. **Criterion with the concrete values written on 2026-11-04**, before printing; results sheet empty. First run with PLA; PETG needs its own |
| Plate and slicing | The three test pieces as one 3MF on the A1 bed (`scripts/plate.py`) and sliced with the versioned profile (`scripts/slice.py`, profiles in `printer/bambu-studio/`), so the 3 runs are the same job. **Built and checked against Bambu Studio 2.9.2.62 on 2026-12-02** |
| Update tolerances | Each value changed in `light_cad/tolerances.py` cites the probe and the date. None changed yet |
| Verification part | The pin and socket with `CLEARANCE_SLIDE` and the M3 hole of the closing criterion. **It is designed after updating the tolerances**, not before: it would test the textbook values |

**Closed when:** a pin and a socket designed with `CLEARANCE_SLIDE`, and an M3 hole with
`SCREW_CLEARANCE_HOLE["M3"]`, come out of the printer and fit as they should **the first time**,
with the usual material (the first run, PLA).

---

## Phase 3 — First useful part designed with AI · pending

The first part that I really use, and that I have not drawn myself.

### What it includes

| Item | Note |
| --- | --- |
| Choose parts | 1 to 3 real, small parts (a holder, an adapter, a box with a lid…). **The user chooses them** |
| Specification | README of each part with critical measures, fits and print constraints, written before the code |
| Design with Claude | Claude writes the script from the specification; it is iterated with tests and renders |
| Print and measure | The critical measures, with calipers; the result in the part's README |
| Log | Per part: iterations until printable, prints until valid, minutes of human intervention, what failed. It feeds the probe [`ai-cad-workflow`](probes/ai-cad-workflow.md) |

**Closed when:** at least one part is printed, meets all its critical measures and is in use,
designed without opening Fusion 360, with its iteration log complete.

---

## Phase 4 — Compare AI approaches for CAD · pending

Is Claude + build123d the best way for an AI to design my parts, or just the first one I tried?

### What it includes

| Item | Note |
| --- | --- |
| Fixed battery of cases | The phase 3 specifications plus 2–3 new ones of increasing difficulty (fits, threads, parts with curves) |
| Candidates | Claude + build123d (reference) · Claude + OpenSCAD · Claude + CadQuery · Claude + SolidCraft via MCP (Fusion-style parametric CAD; a candidate, it does not reopen the parked MCP) · Claude + Sculta (declarative language for agents, mesh kernel) · Claude 3D Builds (chat product, beta) · a text-to-parametric-CAD service · Fusion 360 by hand as the human reference. Text to mesh (generative models) only for decorative parts, outside the fit comparison |
| Metrics | Valid solid · critical measures within tolerance · iterations until printable · human minutes · fits on the first print |
| Suite | If the comparison is repeated, add the `probe-suite` module of the standard (`benchmarks/suite.yaml`, `candidates.yaml`, results in CSV) |
| Probe | [`ai-cad-workflow`](probes/ai-cad-workflow.md) with a verdict and its experiment IDs |

**Closed when:** the probe has a verdict with evidence A (measured on the fixed battery) and the
decision is in `docs/decisions.md`: which approach is the default and for what type of part.

---

## Phase 5 — Common library and catalog · pending

### What it includes

| Item | Note |
| --- | --- |
| Extract to `light_cad/` | Whatever has been repeated in two or more parts: boxes with a lid, housings for threaded inserts, clips, hinges |
| README of each part with a render | To find a part without opening the script |
| Decide whether to publish | Whether it goes into the portfolio and how. **User's decision** |

**Closed when:** two new parts are designed using only blocks from `light_cad/` and parameters, with
no repeated geometry.

---

## Threads and gears · in progress (started 2026-12-16)

Proposed and started on 2026-12-16; the user approved the coupon sizes the same day. Done: library
probe, both packages pinned, the skill (2026-12-16), and both coupons specified, approved, modelled
and tested with the probe [`threads-gears-coupons`](probes/threads-gears-coupons.md) criterion
written (2026-12-17). Waiting to be printed (new printer, planned for 2027-01).

A guided way to put a thread or a gear on a part: a skill that **asks** what the feature has to do,
**proposes** printable parameters with the reason for each, waits for confirmation and only then
generates the geometry with an existing library. Not a generator written from scratch:
`bd_warehouse` and `py_gearworks` (see [references.md](references.md)) already draw the profiles.
What is missing is the judgement: what a 0.4 mm nozzle can resolve, which fit this printer needs,
and when a thread should not be printed at all (a heat-set insert or a nut trap instead). Same
pattern as `print-setup`: read, propose a table, wait, write.

Independent of the main phases. Threads and gears are fits, so principle 2 applies: the skill can
be written now, but its clearance and backlash values stay "guess" until the coupons below are
printed and measured.

### What it includes

| Item | Note |
| --- | --- |
| Choose libraries | Probe `threads-gears-library`, criterion written before trying: valid solid, build time, clearance or backlash exposed as a parameter, installs next to the pinned `build123d` 0.13. Threads: `bd_warehouse` 0.4.0 (`thread.py`, ISO fasteners; requires `build123d>=0.12,<0.14`) against `kevmasajedi/123DScrew` (trapezoidal/ACME with FDM clearance). Gears: `bd_warehouse` (`gear.py`) against `py_gearworks` 0.0.25 (spur and helical with backlash; pre-1.0, adds `scipy`). A new dependency goes through `/security-review` and an entry in [decisions.md](decisions.md) |
| Skill `threads-gears` | `.agents/skills/threads-gears/SKILL.md`, with `/threads-gears <part>` in `.claude/commands/` like the other workflows. (1) **Ask**: what it mates with (printed–printed, a metal screw, a bought gear or a motor shaft), load, how often it is screwed, axis relative to the bed, ratio or centre distance. (2) **Propose** a table (setting, value, why, source): for a thread, standard or trapezoidal, pitch, clearance, lead-in chamfer, orientation, or an insert instead; for a gear, module, teeth, pressure angle, face width, backlash, bore fit. (3) **Wait.** (4) Write the parameters at the top of the script, the critical measures in the README and the test that asserts them. No fit value is invented: it comes from `light_cad/tolerances.py`, a probe, or is marked "guess" |
| Calibration coupons | `projects/calibration-thread/` (one bolt, nuts at 3–4 clearances, a coarse ISO and a trapezoidal size) and `projects/calibration-gear/` (a gear pair on a plate at 2–3 backlash values). Measured in a probe; values such as `THREAD_CLEARANCE` or `GEAR_BACKLASH` enter `light_cad/tolerances.py` only with it |
| Extract to `light_cad/` | Thin `light_cad/threads.py` / `gears.py` wrappers only when two parts use them (principle 5); until then the code lives in the part script |
| Phase 4 note | In [`ai-cad-workflow`](probes/ai-cad-workflow.md) the skill counts as part of the Claude + build123d candidate; say so in the results so the comparison stays fair |

**Closed when:** a printed–printed thread pair and a gear pair, designed through the skill, work on
the first print (the nut runs the full length by hand without binding; the gears turn a full
revolution without binding or skipping), with the coupon values in a probe and the skill's
questions and proposal logged in the part's README.

---

## Printing and catalog improvements · backlog

Optional workflow improvements independent of the main phases. Concepts are inspired by
`xiao-villamor/PrintStash` (see [references.md](references.md)): ideas only, never copy code,
since PrintStash is ELv2 and `light-cad` is MIT.

| Item | What it adds | How to verify |
| --- | --- | --- |
| Slicer settings diff & print outcome link | Show the effective diff between base profiles (`printer/bambu-studio/`) and `projects/<part>/print.json`, and compare slicer settings across print attempts (good vs failed) to feed `/print-issue` | Unit tests on diff calculation + visual check in the catalog print panel on a part with `print.json` |
| G-code layer preview in the catalog | Inspect layers, supports, seams and first layer in the browser using vendored `three.js` (`web/vendor/`), reading `Metadata/plate_1.gcode` from the sliced `.gcode.3mf` produced by `scripts/slice.py` without opening Bambu Studio | Browser check in the catalog after slicing a part, scrubbing layers and toggling travel/extrusion moves with no new dependencies |
| Post-print log pre-fill from the A1 | Optional CLI flag or command using `light_cad/printer.py` MQTT state plus the slice `.report.json` to draft a row in the part README's "Prints" table (date, material, estimated time/grams, `print.json` used), leaving only caliper measurements for the user | Unit tests against mocked MQTT/report data checking no existing README rows are corrupted and no caliper numbers are invented |
| Filament cost estimate | Optional price per kg by material in `docs/printer.md` so `scripts/slice.py` and the catalog print panel show approximate filament cost alongside time and grams | Unit test on cost calculation (and graceful omission when no price is configured) + check in the catalog print panel |

---

## Parked

Decided not to do now, with the reason, so as not to reopen it by accident.

| Idea | Why not now | What would reopen it |
| --- | --- | --- |
| Add to the portfolio | The repo itself is published without waiting for phase 3 (user's decision, 2026-12-08); the portfolio entry is a separate call | The user asks for it |
| Web catalog with viewer and parameters | Without parts, there is no catalog. **Half reopened on 2026-10-26**: the exploration (3D viewer on localhost) is done, and on 2026-11-04 editable parameters (`POST /api/regenerate`), critical measures, print log and filters were added; only publishing is missing | Phase 5, more than 10 parts, or publishing outside this machine |
| CAD MCP server for the agent | The agent already writes and runs Python; an MCP only adds a layer | Rendering or measuring from scripts falls short in phase 1 |
| Assemblies with motion | Outside the scope of "small parts" | A real part from phase 3 needs it |
