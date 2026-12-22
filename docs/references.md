# References: open-source repos for the same needs

> Researched on 2026-12-02 (addendum on 2026-12-08 for `build123d` part libraries and LLM CAD
> skills, and on 2026-12-15 for generative design; GitHub search API/docs for stars, last push and
> licence; README and doc files for what
> each one does). Nothing was cloned or run. Many are young, single-maintainer repos: **read them,
> don't depend on them**. AGPL/GPL code is read and re-implemented, never copied into this MIT
> repo. Check again before relying on any line here.

## Read first

| Repo | Why |
| --- | --- |
| [Shavvimal/shambu](https://github.com/Shavvimal/shambu) (MIT) | Claude Code plugin for Bambu Studio: spec → 3MF → headless slice, variant sweeps (time and grams per orientation). Its `skills/shambu/references/` documents the CLI and the 3MF format from Bambu Studio's source |
| [ZHT0711/bambu-slice-mcp](https://github.com/ZHT0711/bambu-slice-mcp) (MIT) | Why `--load-settings` ignores `inherits`, how to flatten presets, and the "sweep one setting, compare time and filament" pattern |
| [Sunwood-ai-labs/bambu-cli](https://github.com/Sunwood-ai-labs/bambu-cli) (MIT) | Slice → FTPS upload → MQTT start on an A1 mini with LAN Only and Developer Mode. The pipeline of our stage 3 |
| [Doridian/OpenBambuAPI](https://github.com/Doridian/OpenBambuAPI) (GFDL) | Protocol docs: MQTT topics, the `project_file` payload, FTPS |
| [kerryshi/cad-agent](https://github.com/kerryshi/cad-agent) (MIT) | Same philosophy as this repo: frozen spec → CadQuery → checks derived from the spec (never written by the code agent) → slice → print, with measured results per model |

## By need

| Need | Repo | Licence | Take from it |
| --- | --- | --- | --- |
| Send to the A1 | [BambuTools/bambulabs_api](https://github.com/BambuTools/bambulabs_api) | MIT | Python FTPS + MQTT, `start_print_3mf`. Defaults to watch: `ams_mapping`, hard-coded `textured_plate`, TLS without verification |
| Send to the A1 | [schwarztim/bambu-mcp](https://github.com/schwarztim/bambu-mcp) | MIT | Explains the January 2025 firmware authorisation change; Developer Mode is the sane route |
| Printer state | [greghesp/ha-bambulab](https://github.com/greghesp/ha-bambulab) | MIT | Best-kept decoder of the A1's MQTT report (HMS error codes) |
| Slicer settings by LLM | [tumaysolak/bambu-studio-skill](https://github.com/tumaysolak/bambu-studio-skill) | MIT | `bambu_profiles.py flatten`, `fix_3mf.py`, a list of CLI exit codes on an A1 mini |
| Slicer settings by LLM | [OrcaSlicer/OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer), [bambulab/BambuStudio](https://github.com/bambulab/BambuStudio) | AGPL | Ground truth for process key names and the CLI (`src/BambuStudio.cpp`, `resources/profiles/BBL/`). Read only |
| Printed-part problems | [hyungjungkim/3D-printing-troubleshooting-guide](https://github.com/hyungjungkim/3D-printing-troubleshooting-guide) | CC BY 4.0 | Problem / cause / solution tables made for LLMs (generic FDM). Used by `/print-issue` |
| Printed-part problems | [csherm08/print-autopsy](https://github.com/csherm08/print-autopsy), [OnurCem/platesentry](https://github.com/OnurCem/platesentry) | MIT | Camera stills per layer → Claude explains a failure; local vision model watching for spaghetti |
| Plates | [gstark/bambu3mf](https://github.com/gstark/bambu3mf) | MIT | Writes Bambu Studio project 3MF (several plates in one file). An option if plain 3MF falls short |
| Plates | [secnot/rectpack](https://github.com/secnot/rectpack), [Ultimaker/pynest2d](https://github.com/Ultimaker/pynest2d) | Apache · LGPL | Better packing than our rows, if a bed ever gets crowded |
| Fit calibration | — | | No open repo of fit or clearance coupons was found: ours (`projects/calibration-*`) is the work |
| Compare LLM-CAD | [pzfreo/build123d-mcp](https://github.com/pzfreo/build123d-mcp), [jdilla1277/agentcad](https://github.com/jdilla1277/agentcad) | Apache | build123d tool loops for agents with self-reported benchmark gains: candidates for phase 4 |
| Compare LLM-CAD | [Pan-Chera/Multi-Agent-CAD](https://github.com/Pan-Chera/Multi-Agent-CAD), [Adam-CAD/CADAM](https://github.com/Adam-CAD/CADAM), [jmwright/cadquery-llm-skill](https://github.com/jmwright/cadquery-llm-skill) | MIT · GPL · Apache | A visual judge, an OpenSCAD baseline, CadQuery prompt content |
| Compare LLM-CAD | [CAD-bench/cad-bench](https://github.com/CAD-bench/cad-bench), [zalo/Fusion360GalleryDataset-build123d](https://github.com/zalo/Fusion360GalleryDataset-build123d) | — | Benchmark suite for `build123d` agents (methodology reference for phase 4 `ai-cad-workflow`) and Fusion 360 models translated to `build123d` scripts |
| Compare LLM-CAD, print checks | [wrong-nebula/sculta](https://github.com/wrong-nebula/sculta) (added 2026-12-12) | GPL-3.0 | Candidate for phase 4 (`ai-cad-workflow`). Its optional `sculta-print` crate documents a `check` command that accepts STL, so it might check our `build123d` exports as a separate program: wall thickness, overhangs, bridges, floating islands, bed fit, with a Bambu A1 profile. Also worth reading: its auto-orientation criteria and its table of heat-set inserts. Read only, never copy code; not tried |
| Compare LLM-CAD | [tangency-labs/solidcraft](https://github.com/tangency-labs/solidcraft) (added 2026-12-15) | MIT or Apache-2.0 | Candidate for phase 4 (`ai-cad-workflow`): parametric CAD in Rust with a built-in MCP server, CLI and Python scripting, STEP and 3MF in and out. Not tried |
| Compare LLM-CAD | [Claude 3D Builds](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds) (added 2026-12-22, [announcement](https://claude.com/changelog/design-3d-parts-in-claude); a hosted product, not a repo) | Proprietary | Candidate for phase 4 (`ai-cad-workflow`): beta that designs parts in chat and exports STEP (no feature history), STL and 3MF. Not tried |
| Parts | [build123d/bd_warehouse](https://github.com/build123d/bd_warehouse) | Apache | Fasteners, threads, gears: before modelling one in `light_cad/`. **Adopted for threads** (`requirements.txt`, probe `threads-gears-library`, 2026-12-16); its gears have no backlash |
| Parts (FDM) | [x0pherl/b3dkit](https://github.com/x0pherl/b3dkit) | MIT | Dovetails/snugtails, click-fits, twist-snaps, ball-and-socket joints, bolt/nut traps, heat-set insert recesses, hexwall venting, and sliding-lid boxes for `build123d`. Read or adapt patterns into `light_cad/` before hand-modelling joints |
| Parts (FDM) | [kevmasajedi/123DScrew](https://github.com/kevmasajedi/123DScrew) | MIT | 3D-printable trapezoidal/ACME screws, nuts and inserts with configurable clearance in `build123d` (more reliable on a 0.4 mm nozzle than fine ISO threads). Not adopted: a single script, not installable as a package (probe `threads-gears-library`, 2026-12-16) |
| Parts | [GarryBGoode/py_gearworks](https://github.com/GarryBGoode/py_gearworks) | Apache-2.0 | Involute spur and helical gear generator with backlash returning `build123d` solids. **Adopted for gears** (`requirements.txt`, probe `threads-gears-library`, 2026-12-16) |
| Parts | [Ruudjhuu/gridfinity_build123d](https://github.com/Ruudjhuu/gridfinity_build123d) | MIT | Native Gridfinity baseplates and bins in `build123d` |
| LLM skills & docs | [gumyr/build123d (llms.txt)](https://build123d.readthedocs.io/llms.txt) | Apache-2.0 | Official `llms.txt` and `llms-full.txt` maintained per `build123d` release; source of truth alongside our local `scripts/sync_build123d_skill.py` |
| LLM skills & docs | [earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad), [cyberchitta/cad-khana](https://github.com/cyberchitta/cad-khana), [rawwerks/VibeCAD](https://github.com/rawwerks/VibeCAD) | MIT · Apache-2.0 · MIT | `build123d` agent skills, assembly/printability checks and CAD recipes. Tied to their own CLIs/servers (`cadgen`, custom DSL), so do not install raw over `AGENTS.md` / `CLAUDE.md`; read periodically for patterns to adopt into our own skills |
| Print library & slicer workflow | [xiao-villamor/PrintStash](https://github.com/xiao-villamor/PrintStash) | ELv2 | Concepts only (never copy code into this MIT repo): slicer-settings diff between good/failed runs, browser G-code layer preview, post-print log capture, and filament cost estimation |
| List | [hypery11/awesome-bambu-lab](https://github.com/hypery11/awesome-bambu-lab) | CC0 | ~290 Bambu tools; where to look for new ones |
| List | [phillipthelen/awesome-build123d](https://github.com/phillipthelen/awesome-build123d) | — | Curated index of `build123d` libraries, viewers and tools |

## Pending review

Repos queued for inspection before deciding whether they belong in `## By need`, a skill, or a
phase 4/backlog item. Do not install, run, or copy code before checking the licence and running
`/security-review`.

| Added | Repo | Area | Why it looks interesting & what to check |
| --- | --- | --- | --- |
| 2026-12-13 | [gaberdiel3d/Voxwerk](https://github.com/gaberdiel3d/Voxwerk) | FDM topology optimization | Python topology optimization built for FDM printing: takes STEP/STL, models the weaker bond between layers, limits overhang angles and checks strength. **Docs read on 2026-12-15, not run; verdict: try it on the first load-bearing part of phase 3.** Licence Apache-2.0 (name and logo excluded). Command line driven by YAML (`python -m voxwerk rechne <file>.yaml`). Areas can be protected, and the README says STEP export keeps them as exact CAD geometry. About 3 GB in its own Python 3.12 environment (never in our `.venv`) and roughly 10 GB of RAM per million elements. Limits: before 1.0, assumes near-solid infill, strength not calibrated against physical tests. **Still to check**: whether STEP export works without the GUI (the documented command-line run writes STL only), and whether protected faces stay within caliper tolerance |

## Reviewed, not adopted

Docs and repo metadata read, nothing run. Listed so they are not evaluated again by accident.

| Reviewed | Repo | Licence | Why not now | What would reopen it |
| --- | --- | --- | --- | --- |
| 2026-12-15 | [FreeCAD/FreeCAD](https://github.com/FreeCAD/FreeCAD) | LGPL-2.1 | `build123d` already defines the geometry and exports STEP; this would be a second CAD system | A need `build123d` cannot cover |
| 2026-12-15 | [Dhondtguido/CalculiX](https://github.com/Dhondtguido/CalculiX) | GPL-2.0 | Finite element solver: could answer whether a part holds its load, but no part needs it yet. Only as an external program, never copied code. Voxwerk's docs report that Windows Smart App Control blocks their conda build | A load-bearing part that needs a stress check independent of Voxwerk |
| 2026-12-15 | [pytorch/pytorch](https://github.com/pytorch/pytorch) | BSD-3-Clause text (GitHub reports `NOASSERTION`) | A framework, not an optimizer: the shape optimization would have to be written here | Voxwerk falls short and writing our own optimizer is justified |
| 2026-12-15 | [SpatiaOS/Procedura](https://github.com/SpatiaOS/Procedura) | MIT | Outputs OpenSCAD source and meshes, not STEP; its setup script supports only Linux x86_64 | Phase 4 needs another OpenSCAD-based candidate |

## Findings that change our design

Sources are the repos above (mostly shambu's `references/01-source-cli.md` and
`03-3mf-format.md`, read from Bambu Studio 02.08.02.61; bambu-studio-skill's `SKILL.md`,
verified on an A1 mini). Third-party statements; to confirm on our printer.

- **Presets must be flattened.** The CLI keeps `inherits` as a plain string and never resolves
  it: a user preset passed as is slices with only its own keys and defaults for the rest,
  silently. `slice.py` has to flatten the chain from Bambu Studio's system profiles.
- **Bed type.** The CLI uses "Cool Plate" unless `--curr-bed-type` is given; it ignores the
  machine's `default_bed_type`. That changes bed temperatures.
- **`--export-3mf` + `--outputdir`**: a bare file name with `--outputdir` (what we do); an
  absolute path joined to it fails (exit 243). `--arrange 0` needs the objects already on the
  bed (ours are, 0–256 mm). Keep `--orient 0`: `--orient 1` overwrites per-object settings.
- **Plain 3MF** (not written by Bambu Studio) loads as geometry only, with its positions read
  from the build transforms. Whether `--arrange 0` keeps them is not stated anywhere: test it.
- **Sending a print** (stage 3): MQTT over TLS on 8883, topic `device/<serial>/request`, user
  `bblp`, password the LAN access code; FTPS with implicit TLS on 990. Upload the sliced
  `.gcode.3mf`, then send `project_file` with `param: Metadata/plate_1.gcode`. On current
  firmware, third-party print commands need **LAN Only and Developer Mode**.

## Periodic upstream skill review

Review external skills and `build123d` docs every **3–4 months**, or whenever bumping `build123d` in
`requirements.txt`:

- **Last reviewed**: `2026-12-08`
- **Next review**: `2027-03-08`

What to check:

1. `gumyr/build123d` release notes & `llms.txt` (new primitives or deprecations; run
   `scripts/sync_build123d_skill.py` after bumping `requirements.txt`).
2. Upstream CAD skills (`pzfreo/build123d-mcp` `llms.md`/skills, `earthtojake/text-to-cad`
   `skills/cad/SKILL.md`, `cyberchitta/cad-khana` `SKILL.md`, `rawwerks/VibeCAD`) for better
   geometric selection, repair, or DFM recipes to selectively port into `.agents/skills/build123d/`
   or `.agents/skills/fdm-part-design/` (and sync `.claude/skills/`).
3. FDM component repos (`x0pherl/b3dkit`, `build123d/bd_warehouse`, `kevmasajedi/123DScrew`) for
   reusable joint patterns.
4. Run `/security-review` before adopting any external dependency or script.
