# References: open-source repos for the same needs

> Researched on 2026-12-02 (GitHub search API for stars, last push and licence; README and doc
> files for what each one does). Nothing was cloned or run. Many are young, single-maintainer
> repos: **read them, don't depend on them**. AGPL/GPL code is read and re-implemented, never
> copied into this MIT repo. Check again before relying on any line here.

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
| Parts | [build123d/bd_warehouse](https://github.com/build123d/bd_warehouse) | Apache | Fasteners, threads, gears: before modelling one in `common/` |
| List | [hypery11/awesome-bambu-lab](https://github.com/hypery11/awesome-bambu-lab) | CC0 | ~290 Bambu tools; where to look for new ones |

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
