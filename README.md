<p align="center">
  <img src="docs/branding/light-cad-hero.jpg" alt="Light CAD: parts designed as code, finished when measured. Line drawing of the truncated-triangle lamp exploded with its dimensions, assembled, and switched on" width="100%">
</p>

# Light CAD

> Small 3D-printable parts designed as code (Python + build123d), and a test bench to measure how
> far an LLM can design them instead of drawing them by hand in Fusion 360.

**Status**: phase 2 in progress (calibrating the printer). The up-to-date status lives in
[docs/status.md](docs/status.md) and the phased plan in [docs/roadmap.md](docs/roadmap.md).

---

## Setup

The commands are for **Windows with PowerShell**, which is what the project is used on. Run them
from the folder where you want the repo. (macOS/Linux at the end of this section.)

### What you need first

| Tool | Version | Check with |
| --- | --- | --- |
| Git | any recent | `git --version` |
| Python, with the `py` launcher | **3.11 to 3.14**. 3.15 does not work yet: build123d 0.13 stops at 3.14 | `py --list` |

### 1. Get the code

```powershell
git clone https://github.com/Keizer55/light-cad.git
cd light-cad
```

### 2. Create the virtual environment and install

```powershell
py -3.14 -m venv .venv                       # or -3.13 / -3.12 / -3.11, whichever you have
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements.txt` is enough to build and view parts; `requirements-dev.txt` adds the tests,
the linter and the secret scanner on top of it. Everything goes into `.venv\`, nothing is
installed system-wide.

You do not need to activate the venv: the Python commands in this README call
`.\.venv\Scripts\python.exe` directly, so PowerShell's execution policy does not get in the way.

### 3. Turn on the secret scan (only if you will commit)

```powershell
.\.venv\Scripts\pre-commit.exe install
```

From then on every `git commit` runs gitleaks and stops the commit if it finds a key or token.
Once per clone.

### 4. Check that it works

```powershell
.\.venv\Scripts\python.exe -m pytest
```

It builds every part and checks its critical measures, so it takes a few minutes. All green
means the setup is done.

To check the rest (Bambu Studio and its version, your presets, the plate type, the printer
settings) in one go, run `.\.venv\Scripts\python.exe scripts\doctor.py` and paste its report if
something is ❌. It only reads: it never starts Bambu Studio and never shows a secret. Add
`--printer` to also check that the printer answers on its ports.

No environment variables are needed to build, view or slice with default paths. Optional settings (custom `BAMBU_STUDIO` path, and LAN credentials for `scripts/send.py`) are documented in [`.env.example`](.env.example).

### 5. Optional: a desktop shortcut for the catalog

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1
```

It creates **Light CAD** on your desktop, with the project's lamp icon. Double-clicking it
starts the [web catalog](#web-catalog--browse-parts-renders-illustrations-and-docs) in a
minimized console and opens `http://127.0.0.1:3940` in the browser as soon as it answers. The
first time it builds the site first, so the browser can take a few minutes to open.

- **To stop the catalog**, close that console (it is in the taskbar).
- **If you move or rename the repo folder**, run the command again: the shortcut points to the
  old path.
- **To remove it**, delete `Light CAD` from the desktop; nothing else was installed.

`-ExecutionPolicy Bypass` applies only to that one run, so it works even if your policy blocks
scripts; the shortcut itself starts `scripts\catalog.ps1` the same way. Without a shortcut,
`powershell -ExecutionPolicy Bypass -File .\scripts\catalog.ps1` does the same from a terminal
(add `-Rebuild` to rebuild the site first).

### macOS and Linux

Not the main platform, but the Python side is the same. Use `python3.14 -m venv .venv` and
`.venv/bin/python` instead of `.\.venv\Scripts\python.exe`, and `/` in paths. The `.ps1`
scripts and the desktop shortcut are Windows-only; run `scripts/serve_catalog.py` instead.
One test, `test_server_reports_port_in_use`, uses a Windows-only socket option and fails there.

## Seeing the parts

There are two browser tools, both bound to localhost only. Use the **catalog** to browse
everything that is already built; use the **3D viewer** to look at a part live while you are
changing its script.

### Web catalog — browse parts, renders, illustrations and docs

```powershell
.\.venv\Scripts\python.exe scripts\serve_catalog.py
```

Open `http://127.0.0.1:3940`. Each part page has four tabs: the interactive 3D model (one toggle
per block, an exploded view and the STL/STEP downloads), the spec README, the 4 renders and the
assembly illustrations; each tab has its own URL. The `docs/` folder is there too.

The site is static and lives in `artifacts/web/`. The first run builds it; after that, the
server warns you when parts or docs are newer than the site, and you rebuild with:

```powershell
.\.venv\Scripts\python.exe scripts\serve_catalog.py --rebuild
# or just one part, without serving:
.\.venv\Scripts\python.exe scripts\build_catalog.py --piece <part>
```

### 3D viewer — a live look at one part

```powershell
.\.venv\Scripts\python.exe scripts\view.py <part>
```

Sends the part's `build()` to the 3D viewer in the browser, where you rotate it by dragging.
It starts the server on `http://127.0.0.1:3939` if nothing is listening there and leaves it
running. Each run opens a new tab and sends the part to the newest one; old tabs keep what
they had. `--no-open` skips the new tab when the page is already open, `--explode` opens it
in exploded view, and `--stop` shuts the viewer down.

In Claude Code, `preview_start` with `.claude/launch.json` starts either server in the preview
pane ("Visor 3D" on 3939, "Catálogo web" on 3940).

**Multi-block parts.** If the part script defines `assembly()` (a `{name: solid}` dict with
each block in its assembled position) and, optionally, `VIEW_COLORS` and `VIEW_ALPHAS`, the
viewer shows the blocks as separate objects, each with its own colour, the translucent PLA one
with transparency. With `--explode`, the `E` control at the bottom right separates the blocks
and the play button animates it. The lamp (`projects/lamp-truncated-triangle/`) uses it today.

**Why not `python -m ocp_viewer`.** Both the viewer and `view.py` go through
`scripts/viewer_server.py`, which only lets the viewer's own page open the WebSocket:
`ocp_viewer` does not check the origin, so any website open in the browser could write files
to disk while the viewer runs. The wrapper also keeps the OCP logo from being drawn over a part
that arrived before the page finished loading, and remembers the last part sent so any tab
that opens or reconnects later receives it. `python -m ocp_vscode` no longer serves a browser
viewer either: since `ocp_vscode` 4.2 it lives in the `ocp_viewer` package. The VS Code
extension "OCP CAD Viewer" still works for viewing a part inside the editor.

## Printing with Bambu Studio

Three steps, each optional. Steps 1 and 2 stay on your own PC; only step 3 talks to the printer over your local network.

**1. A ready-to-slice plate.** `scripts\plate.py` puts every block of the parts you name on the
A1 bed, each in the print orientation its README gives, resting on the plate and spaced out,
and writes a 3MF to `artifacts\plates\`. What does not fit one bed goes to another file
(`-plate2.3mf`, …). `--open` opens it in Bambu Studio, where you only pick the printer,
filament and process before slicing.

```powershell
# the three calibration pieces of phase 2, as one print job
.\.venv\Scripts\python.exe scripts\plate.py calibration-holes calibration-clearance calibration-walls --name calibration --open
```

In the catalog, **Abrir en Bambu Studio** (in the part sheet, under «Imprimir») does the same
for one part, with the values in the parameters form. The same section shows the part's
geometry facts and warnings, its slicer settings (`print.json`) and its print issues, and
**Laminar** slices it with `slice.py` and shows time, grams and warnings.

**2. Slice without opening the app.** `scripts\slice.py` builds the plates and slices them with
Bambu Studio's command line, then prints the time, filament and warnings that Bambu Studio
reports (`plate 1: 1 h 02 min · 12.3 g (4.10 m) · uses supports`). The sliced file and a
`.report.json` go to `artifacts\slices\`; `--open` opens the sliced file to review it and press
Print. It needs your three profiles copied once to `printer\bambu-studio\` (its README says
how); it completes them from Bambu Studio's own presets, because the command line would
otherwise slice with defaults for everything they inherit. A part's own settings, in
`projects\<part>\print.json`, go on top. `--bed-type` sets the plate (Textured PEI by default).

```powershell
.\.venv\Scripts\python.exe scripts\slice.py calibration-holes calibration-clearance calibration-walls --name calibration
```

**3. Send to the printer.** `scripts\send.py <file>.gcode.3mf` sends a sliced file from
`artifacts\slices\` to the A1 over your network. On its own it is a **dry run**: it checks the file,
shows what it would send and reads the printer's state, changing nothing. `--go` really
prints: only if the printer is idle, after a checklist (plate clear, right filament, the bed type
matches) and after you type the last 4 characters of its serial. `--status` only reads.
It needs **LAN Only and Developer Mode** on the printer and three settings (IP, serial, access
code) in `.env` or the environment, as `.env.example` explains; the access code is never shown.
The first connection needs `--trust-new-cert`: it remembers the printer's certificate
(`printer/known_printer.json`, not in git) and refuses a different one afterwards, before the
access code is sent. The AMS is not supported yet: load the filament the slice expects.

```powershell
.\.venv\Scripts\python.exe scripts\send.py artifacts\slices\calibration.gcode.3mf                       # dry run
.\.venv\Scripts\python.exe scripts\send.py artifacts\slices\calibration.gcode.3mf --trust-new-cert --go # first real print
```

### Claude proposes the print, and diagnoses what went wrong

Two Claude Code commands, run in this repo:

- **`/print-setup <part>`**: Claude reads the part's spec, `docs/printer.md` and the geometry
  facts of each block as printed (`scripts\print_facts.py <part>`: bed contact, overhangs, holes,
  thin walls, tip ratio) and proposes orientation, supports and slicer settings, each with its
  reason. Nothing is written until you confirm; then they go to the README's "Slicer settings"
  table and to `projects\<part>\print.json`, which `slice.py` applies.
- **`/print-issue <part> <what happened>`**: report a problem with a printed part (it does not
  fit, warped, strings, a hole came out small…), with a photo and your caliper numbers. Claude
  separates the likely cause (design, orientation or slicer, material or printer, a tolerance
  not yet calibrated), proposes one fix at a time and logs it in the part's "Print issues";
  lessons that apply to other parts go to [docs/print-issues.md](docs/print-issues.md). It uses a
  [troubleshooting guide](docs/references/fdm-troubleshooting/ATTRIBUTION.md) (CC BY 4.0).

Other open-source projects that solve similar needs, and what we took from them:
[docs/references.md](docs/references.md).

Bambu Studio is looked for in `C:\Program Files\Bambu Studio\`. If yours is elsewhere, set
`BAMBU_STUDIO` to the full path of `bambu-studio.exe` (see `.env.example`).

## What it is and why

Designing simple parts in Fusion 360 is slow for what they are: a box, a bracket, an adapter.
Written as code, dimensions are named parameters, print tolerances come from a single file, and
a part is readjusted by changing a number. And code is exactly what an LLM writes well: the goal
is to describe the part in a spec, let Claude write the script, look at it, print it and measure
whether it fits. The repo holds the parts and also the evidence of how well that workflow works.

## How we work

You bring the idea, the dimensions and the calipers. Claude writes the model, checks it and
fixes it. **A part is done when it is printed and measured, not when the model looks right.**

### Where everything goes

Each part is a folder, `projects/<part>/`. Everything that is an *input* to the part (the
drawing, the dimensions) is in git; whatever is *generated* from it (STL, renders) is not.

| What | Where | In git |
| --- | --- | --- |
| Main sketch or photo | `projects/<part>/boceto.jpg` | yes (up to ~2 MB) |
| More photos or screenshots (the object it fits, another view) | `projects/<part>/foto-<what>.jpg` | yes |
| Spec: function, critical dimensions, fits | `projects/<part>/README.md` | yes |
| Script with the parameters and `build()` | `projects/<part>/part.py` | yes |
| STL (slicer) and STEP (other CAD) | `projects/<part>/exports/` | no |
| Renders Claude looks at (4 PNG) | `artifacts/renders/<part>/` | no |
| Web catalog site | `artifacts/web/` | no |
| Caliper measurements of the printed part | "Prints" table in the part README | yes |
| Fixes made with AI | "AI iterations" table in the part README | yes |
| Your printer's data (model, nozzle, materials, profile) | `docs/printer.md` | yes |
| Print tolerances and clearances | `common/tolerances.py` | yes |
| Raw measurement output and probe logs | `artifacts/` | no |

**Images.** The catalog's **New part** button (in Spanish, «Nueva pieza») does this for you: you
fill in a form (name, what it is for, material, critical measures, and images by picking,
dropping or pasting them) and it saves the draft in `projects/<part>/` with the images renamed
(`boceto.jpg`, `referencia-2.jpg`...), re-encoded without metadata (GPS included) and shrunk to
2400 px and about 2 MB. It then shows `/new-piece <part>` to paste into Claude Code. Or, by hand: for
Claude to read one, just drag the drawing into the chat (or paste it) and say
what it is. For it to also stay in the repo, copy it yourself into the part folder with that
name (`boceto.jpg`) and give Claude the path: what you paste in the chat cannot always be
written to a file. If it is larger than ~2 MB, shrink it first: images live in git and a part
drawing does not need more.

### The workflow, step by step

#### 1. Say what you want, ideally with a drawing

**Yes, you can upload a drawing.** Claude reads images: a hand sketch on paper, a photo of the
object it has to fit, or a screenshot from another program. A drawing helps much more if it
has:

- **Dimensions in mm** for what matters. Mark the ones that must come out exact (circle them,
  for example): those become the critical dimensions.
- **What it fits with**: "a Ø20 tube measured with calipers goes here", "an M3 screw goes
  here". Measure the real object with calipers; do not trust the nominal size.
- **Which face rests on the print bed**, if you know.
- **A reference object** in the photo (a ruler) if there are no dimensions, although then it
  only gives proportions.

Whatever the drawing is missing, Claude asks. It does not make up critical dimensions.

#### 2. Claude drafts the spec and you confirm it

If you used the catalog form, `/new-piece <part>` starts from that draft: Claude reads the README
and every image, asks for the critical measures that are missing (it does not estimate them),
writes the specification and **waits for your OK** before it models anything. Otherwise Claude
copies `projects/_template/` to `projects/<part>/` and fills in the `README.md` from the
drawing: function, critical-dimensions table with tolerances, fits and how to print it.
**Review it before modelling starts**: it is what gets measured with the calipers later, so
anything not in it does not get checked. The drawing stays in the folder as a reference.

#### 3. Claude models, looks and corrects itself

Claude writes the script (`part.py`) with the parameters at the top and then, without you
opening anything:

1. `pytest -k <part>`: checks the model is a valid solid.
2. `python scripts/render.py <part>`: produces 4 PNG views and looks at them to check the shape
   matches the spec. Hidden edges are dashed, which is how you tell whether a hole goes through.
3. Measures the model with `common/measure.py` (sizes, wall thickness, gaps, hole diameters) and
   compares it with the critical-dimensions table; the part's test (`tests/test_<part>.py`)
   asserts those dimensions from then on.

If something is off, it fixes it and repeats. Each fix is logged in the "AI iterations"
table of the part README.

#### 4. You review it and decide to print

Claude shows you the renders and the dimensions. To rotate it in 3D, open it in the
[viewer](#3d-viewer--a-live-look-at-one-part) with `scripts\view.py <part>`, or browse it in
the [catalog](#web-catalog--browse-parts-renders-illustrations-and-docs).

To change something, ask in words ("move hole 2 mm to the left") or with another drawing.

#### 5. Print

```powershell
.\.venv\Scripts\python.exe projects\<part>\part.py
```

Leaves the STL (for the slicer) and the STEP (to open in any CAD) in `projects\<part>\exports\`.

#### 6. Measure with calipers and close

Measure the critical dimensions on the printed part and give Claude the numbers. It logs them
in the "Prints" table of the part README and fixes the model if something does not fit.
The part is done when it meets all its critical dimensions.

> **Until phase 2 is done, fits may fail on the first try.** The clearances in
> `common/tolerances.py` are textbook values, not yet calibrated against your printer. If a part
> misses a fit by a little, note by how much: that measurement feeds the calibration.

### Everyday commands

From the repo root, in PowerShell. `<part>` is the folder name under `projects/`.

| To | Command |
| --- | --- |
| Browse everything in the web catalog | `.\.venv\Scripts\python.exe scripts\serve_catalog.py` |
| Rebuild the catalog, then serve | `.\.venv\Scripts\python.exe scripts\serve_catalog.py --rebuild` |
| Serve the catalog and open the browser (what the desktop shortcut runs) | `powershell -ExecutionPolicy Bypass -File .\scripts\catalog.ps1` |
| Create the "Light CAD" desktop shortcut (once; see [Setup, step 5](#5-optional-a-desktop-shortcut-for-the-catalog)) | `powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1` |
| Rotate one part in 3D in the browser | `.\.venv\Scripts\python.exe scripts\view.py <part>` |
| See a part's blocks apart (exploded view) | `.\.venv\Scripts\python.exe scripts\view.py <part> --explode` |
| Stop the viewer | `.\.venv\Scripts\python.exe scripts\view.py --stop` |
| Render a part to 4 PNG (what Claude looks at) | `.\.venv\Scripts\python.exe scripts\render.py <part>` |
| Export STL and STEP | `.\.venv\Scripts\python.exe projects\<part>\part.py` |
| Put parts on the A1 plate as a 3MF and open it in Bambu Studio | `.\.venv\Scripts\python.exe scripts\plate.py <part> [<part> ...] --open` |
| Slice with Bambu Studio's command line and see time and grams | `.\.venv\Scripts\python.exe scripts\slice.py <part> [<part> ...]` |
| Send a sliced file to the A1 (dry run; `--go` prints, `--status` only reads) | `.\.venv\Scripts\python.exe scripts\send.py <file>.gcode.3mf` |
| Check the setup in one report | `.\.venv\Scripts\python.exe scripts\doctor.py [--printer]` |
| Geometry facts for printing (overhangs, bed contact, holes, thin walls) | `.\.venv\Scripts\python.exe scripts\print_facts.py <part>` |
| Claude finishes the spec of a draft made with the catalog's New part form, then models it | `/new-piece <part>` (in Claude Code) |
| Claude proposes how to print a part / diagnoses a printed part | `/print-setup <part>` · `/print-issue <part> <what happened>` (in Claude Code) |
| Check that the parts build | `.\.venv\Scripts\python.exe -m pytest` |
| Lint | `.\.venv\Scripts\ruff.exe check .` |

## Architecture

```
common/              shared utilities
  export.py          export to STEP, STL and GLB (export_all, export_glb)
  tolerances.py      FDM print tolerances: clearances, holes, minimum walls
  parts.py           loads a part's build() from projects/ (load_part)
  measure.py         exact measurements of a solid (size, thickness, gap, holes) for tests and Claude
  label.py           embossed labels for calibration pieces
  spec.py            parses part READMEs (critical measures, print log, issues, reference images)
  newpiece.py        validates and writes «Nueva pieza» drafts from the catalog
  refmodel.py        reads and sanitizes STL/STEP reference models attached to drafts
  plate.py           blocks in print orientation, laid out on the A1 bed, written as 3MF
  bambu.py           finds and opens Bambu Studio, flattens presets, slices, reads its report
  printfacts.py      geometry facts of each block as printed, for /print-setup and /print-issue
  printer.py         the A1 over LAN: MQTT and FTPS with a pinned certificate, the print payload
projects/            one folder per part
  _template/         template: spec README + part.py
  lotus11-rear-wheel/
    part.py          script with build() and parameters in mm
    exports/         generated STEP/STL (not versioned)
  calibration-*/     phase 2 test pieces (holes, clearance, walls) and the axle-hole plate
  lamp-truncated-triangle/
  lamp-fit-sample/   the lamp's press-fit joint alone, printed first to check the clearance
scripts/
  render.py          4 PNG views of a part, so Claude can see it
  model_views.py     4 PNG views and dimensions of a reference STL/STEP model
  view.py            live browser 3D viewer for a part (ocp_viewer)
  viewer_server.py   the viewer server, restricted to its own origin and to localhost
  build_catalog.py   builds the static web catalog into artifacts/web/
  serve_catalog.py   serves the catalog on 127.0.0.1:3940
  regenerate.py      rebuilds one part with overridden parameters for the catalog
  plate.py           parts → 3MF on the A1 plate (--open: in Bambu Studio)
  slice.py           parts → sliced with Bambu Studio's command line, with time and grams
  print_facts.py     prints the geometry facts of a part
  send.py            a sliced file → the A1 (dry run by default)
  doctor.py          one report of what the tooling needs on this PC
  probes/            harness for each probe
printer/bambu-studio/ your exported Bambu Studio profiles, for slice.py
web/                 catalog front-end source (three.js and marked vendored in web/vendor/)
tests/               every part builds a valid solid; common/, render, viewer and catalog work
docs/                status, roadmap, decisions, probes
```

A part script defines its parameters at the top, a `build()` function that returns the solid
and, when run directly, exports with `common.export.export_all`. Tests import `build()` without
exporting.

## Documentation

The index, with when to read each document, is in [docs/README.md](docs/README.md).

## License

MIT, see [LICENSE](LICENSE). Vendored files in `web/vendor/` and the fonts in
`docs/branding/hero-wip/fonts/` keep their own licences, next to them.
