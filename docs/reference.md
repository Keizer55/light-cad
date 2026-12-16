# Reference

Seeing the parts, the everyday commands and the layout of the repo.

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

## Everyday commands

From the repo root, in PowerShell. `<part>` is the folder name under `projects/`.

| To | Command |
| --- | --- |
| Set everything up (venv, packages, hook, catalog, shortcut, doctor; safe to rerun) | `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1` |
| Browse everything in the web catalog | `.\.venv\Scripts\python.exe scripts\serve_catalog.py` |
| Rebuild the catalog, then serve | `.\.venv\Scripts\python.exe scripts\serve_catalog.py --rebuild` |
| Serve the catalog and open the browser (what the desktop shortcut runs) | `powershell -ExecutionPolicy Bypass -File .\scripts\catalog.ps1` |
| Create the "Light CAD" desktop shortcut (once; see [the shortcut](setup.md#the-desktop-shortcut)) | `powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1` |
| Remove the "Light CAD" desktop shortcut | `powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1 -Remove` |
| Rotate one part in 3D in the browser | `.\.venv\Scripts\python.exe scripts\view.py <part>` |
| See a part's blocks apart (exploded view) | `.\.venv\Scripts\python.exe scripts\view.py <part> --explode` |
| Stop the viewer | `.\.venv\Scripts\python.exe scripts\view.py --stop` |
| Render a part to 4 PNG (what the agent looks at) | `.\.venv\Scripts\python.exe scripts\render.py <part>` |
| Export STL and STEP | `.\.venv\Scripts\python.exe projects\<part>\part.py` |
| Put parts on the A1 plate as a 3MF and open it in Bambu Studio | `.\.venv\Scripts\python.exe scripts\plate.py <part> [<part> ...] --open` |
| Slice with Bambu Studio's command line and see time and grams | `.\.venv\Scripts\python.exe scripts\slice.py <part> [<part> ...]` |
| Send a sliced file to the A1 (dry run; `--go` prints, `--status` only reads) | `.\.venv\Scripts\python.exe scripts\send.py <file>.gcode.3mf` |
| Check the setup in one report | `.\.venv\Scripts\python.exe scripts\doctor.py [--printer]` |
| Geometry facts for printing (overhangs, bed contact, holes, thin walls) | `.\.venv\Scripts\python.exe scripts\print_facts.py <part>` |
| Agent finishes the spec of a draft made with the catalog's New part form, then models it | `new-piece` skill (`.agents/skills/new-piece/SKILL.md`, or `/new-piece <part>` in Claude Code) |
| Agent proposes how to print a part / diagnoses a printed part | `print-setup` · `print-issue` skills (`.agents/skills/`, or `/print-setup` · `/print-issue` in Claude Code) |
| Agent adds a thread or a gear to a part (asks, proposes, then models) | `threads-gears` skill (`.agents/skills/`, or `/threads-gears` in Claude Code) |
| Check that the parts build | `.\.venv\Scripts\python.exe -m pytest` |
| Lint | `.\.venv\Scripts\ruff.exe check .` |

## Architecture

```
.agents/             cross-agent CAD & workflow skills (build123d, fdm-part-design, new-piece, print-setup, print-issue, threads-gears)
.claude/             Claude Code commands, mirrored CAD skills, .env hook, launch config
light_cad/           the installable package: shared utilities
  export.py          export to STEP, STL and GLB (export_all, export_glb)
  tolerances.py      FDM print tolerances: clearances, holes, minimum walls
  parts.py           loads a part's build() from projects/ (load_part)
  measure.py         exact measurements of a solid (size, thickness, gap, holes) for tests and the agent
  label.py           embossed labels for calibration pieces
  spec.py            parses part READMEs (critical measures, print log, issues, reference images)
  newpiece.py        validates and writes «Nueva pieza» drafts from the catalog
  refmodel.py        reads and sanitizes STL/STEP reference models attached to drafts
  plate.py           blocks in print orientation, laid out on the A1 bed, written as 3MF
  bambu.py           finds and opens Bambu Studio, flattens presets, slices, reads its report
  printfacts.py      geometry facts of each block as printed, for print-setup and print-issue
  printer.py         the A1 over LAN: MQTT and FTPS with a pinned certificate, the print payload
projects/            one folder per part
  _template/         template: spec README + part.py
  calibration-*/     phase 2 test pieces (holes, clearance, walls) and the axle-hole plate
  lamp-truncated-triangle/
scripts/
  render.py          4 PNG views of a part, so the agent can see it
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
tests/               every part builds a valid solid; light_cad/, render, viewer and catalog work
docs/                status, roadmap, decisions, probes
```

A part script defines its parameters at the top, a `build()` function that returns the solid
and, when run directly, exports with `light_cad.export.export_all`. Tests import `build()` without
exporting.
