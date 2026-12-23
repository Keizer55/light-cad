<p align="center">
  <img src="docs/branding/light-cad-hero.jpg" alt="Light CAD: parts designed as code, finished when measured. Line drawing of the truncated-triangle lamp exploded with its dimensions, assembled, and switched on" width="100%">
</p>

# Light CAD

> Small 3D-printable parts designed as code (Python + build123d), and a test bench to measure how
> far an LLM can design them instead of drawing them by hand in Fusion 360.

**Hosted app**: [lightcad.eu](https://lightcad.eu) (invite-only, Google sign-in).

**Status**: phase 2 optional (partial calibration done), ready for phase 3. The up-to-date status lives in
[docs/status.md](docs/status.md) and the phased plan in [docs/roadmap.md](docs/roadmap.md).

![Light CAD demo: the catalog's 3D viewer pulls the lamp's blocks apart and puts them back, then steps through its assembly drawing](docs/demo/light-cad-demo.gif)

---

## Quickstart

You need Windows with PowerShell, Git, Python 3.12 to 3.14 with the `py` launcher (3.15 does not
work: build123d 0.13 stops at 3.14), and an AI coding agent with image support — e.g.
[Claude Code](https://claude.com/claude-code), [Antigravity](https://antigravity.google/), or
[OpenAI Codex](https://openai.com/codex/) (developed primarily with Claude Code; ships standard
`AGENTS.md` and `.agents/skills/` for other agents). Bambu Studio is optional: only to slice and
print.

```powershell
git clone https://github.com/Keizer55/light-cad.git
cd light-cad
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

`setup.ps1` finds a supported Python, creates `.venv`, installs the pinned packages, turns on the
gitleaks pre-commit hook, builds the catalog once, offers the **Light CAD** desktop and Start menu
shortcut and runs `doctor.py`. It is safe to run again; flags: `-Shortcut`, `-NoShortcut`,
`-Minimal`, `-SkipCatalog`, `-Python 3.13`, `-Recreate`.

### Your first part

1. Double-click **Light CAD** (the shortcut).
2. The catalog opens at `http://127.0.0.1:3940`. Click «Nueva pieza», fill the form and add a sketch.
3. Open your AI coding agent (Claude Code, Antigravity, Codex, etc.) in the repo folder.
4. Paste the prompt the catalog shows (`Follow the new-piece skill for projects/<part>/` or `/new-piece <part>` in Claude Code).

Manual install, macOS/Linux and troubleshooting: [docs/setup.md](docs/setup.md).

### Supported AI agents

All project rules (`AGENTS.md`) and CAD/workflow skills (`.agents/skills/`) follow the open
agent-skills convention, alongside `.claude/` wrappers so Claude Code keeps its slash commands:

| Workflow | Claude Code | OpenAI Codex | Antigravity |
| --- | --- | --- | --- |
| Complete a catalog draft and model it | `/new-piece <part>` | `$new-piece <part>` | Auto-discovered `new-piece` skill |
| Propose print orientation & slicer settings | `/print-setup <part>` | `$print-setup <part>` | Auto-discovered `print-setup` skill |
| Diagnose a printed-part issue | `/print-issue <part> <symptom>` | `$print-issue <part> <symptom>` | Auto-discovered `print-issue` skill |
| Add a thread or a gear to a part | `/threads-gears <part>` | `$threads-gears <part>` | Auto-discovered `threads-gears` skill |

The [`light-cad`](.agents/skills/light-cad/SKILL.md) skill is the entry point for any agent, with a
clone, with only the hosted MCP or with neither.

---

## What it is and why

Designing simple parts in Fusion 360 is slow for what they are: a box, a bracket, an adapter.
Written as code, dimensions are named parameters, print tolerances come from a single file, and
a part is readjusted by changing a number. And code is exactly what an LLM writes well: the goal
is to describe the part in a spec, let the agent write the script, look at it, print it and measure
whether it fits. The repo holds the parts and also the evidence of how well that workflow works.

## How we work

You bring the idea, the dimensions and the calipers. The agent writes the model, checks it and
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
| Renders the agent looks at (4 PNG) | `artifacts/renders/<part>/` | no |
| Web catalog site | `artifacts/web/` | no |
| Caliper measurements of the printed part | "Prints" table in the part README | yes |
| Fixes made with AI | "AI iterations" table in the part README | yes |
| Your printer's data (model, nozzle, materials, profile) | `docs/printer.md` | yes |
| Print tolerances and clearances | `light_cad/tolerances.py` | yes |
| Raw measurement output and probe logs | `artifacts/` | no |

**Images.** The catalog's **New part** button (in Spanish, «Nueva pieza») does this for you: you
fill in a form (name, what it is for, material, critical measures, and images by picking,
dropping or pasting them) and it saves the draft in `projects/<part>/` with the images renamed
(`boceto.jpg`, `referencia-2.jpg`...), re-encoded without metadata (GPS included) and shrunk to
2400 px and about 2 MB. It then shows a prompt to paste into your AI agent (`new-piece` skill or
`/new-piece <part>` in Claude Code). Or, by hand: for the agent to read one, just drag the drawing
into the chat (or paste it) and say what it is. For it to also stay in the repo, copy it yourself
into the part folder with that name (`boceto.jpg`) and give the agent the path: what you paste in
the chat cannot always be written to a file. If it is larger than ~2 MB, shrink it first: images
live in git and a part drawing does not need more.

### The workflow, step by step

#### 1. Say what you want, ideally with a drawing

**Yes, you can upload a drawing.** Your agent reads images: a hand sketch on paper, a photo of the
object it has to fit, or a screenshot from another program. A drawing helps much more if it has:

- **Dimensions in mm** for what matters. Mark the ones that must come out exact (circle them,
  for example): those become the critical dimensions.
- **What it fits with**: "a Ø20 tube measured with calipers goes here", "an M3 screw goes
  here". Measure the real object with calipers; do not trust the nominal size.
- **Which face rests on the print bed**, if you know.
- **A reference object** in the photo (a ruler) if there are no dimensions, although then it
  only gives proportions.

Whatever the drawing is missing, the agent asks. It does not make up critical dimensions.

#### 2. The agent drafts the spec and you confirm it

If you used the catalog form, the `new-piece` workflow starts from that draft: the agent reads the
README and every image, asks for the critical measures that are missing (it does not estimate them),
writes the specification and **waits for your OK** before it models anything. Otherwise the agent
copies `projects/_template/` to `projects/<part>/` and fills in the `README.md` from the
drawing: function, critical-dimensions table with tolerances, fits and how to print it.
**Review it before modelling starts**: it is what gets measured with the calipers later, so
anything not in it does not get checked. The drawing stays in the folder as a reference.

#### 3. The agent models, looks and corrects itself

The agent writes the script (`part.py`) with the parameters at the top and then, without you
opening anything:

1. `pytest -k <part>`: checks the model is a valid solid.
2. `python scripts/render.py <part>`: produces 4 PNG views and looks at them to check the shape
   matches the spec. Hidden edges are dashed, which is how you tell whether a hole goes through.
3. Measures the model with `light_cad/measure.py` (sizes, wall thickness, gaps, hole diameters) and
   compares it with the critical-dimensions table; the part's test (`tests/test_<part>.py`)
   asserts those dimensions from then on.

If something is off, it fixes it and repeats. Each fix is logged in the "AI iterations"
table of the part README.

#### 4. You review it and decide to print

The agent shows you the renders and the dimensions. To rotate it in 3D, open it in the
[viewer](docs/reference.md#3d-viewer--a-live-look-at-one-part) with `scripts\view.py <part>`, or browse it in
the [catalog](docs/reference.md#web-catalog--browse-parts-renders-illustrations-and-docs).

To change something, ask in words ("move hole 2 mm to the left") or with another drawing.

#### 5. Print

```powershell
.\.venv\Scripts\python.exe projects\<part>\part.py
```

Leaves the STL (for the slicer) and the STEP (to open in any CAD) in `projects\<part>\exports\`.

#### 6. Measure with calipers and close

Measure the critical dimensions on the printed part and give the agent the numbers. It logs them
in the "Prints" table of the part README and fixes the model if something does not fit.
The part is done when it meets all its critical dimensions.

> **Until phase 2 is done, fits may fail on the first try.** The clearances in
> `light_cad/tolerances.py` are textbook values, not yet calibrated against your printer. If a part
> misses a fit by a little, note by how much: that measurement feeds the calibration.

## Seeing the parts

```powershell
.\.venv\Scripts\python.exe scripts\serve_catalog.py     # the web catalog, at http://127.0.0.1:3940
.\.venv\Scripts\python.exe scripts\view.py <part>       # a live 3D look at one part
```

The catalog is for browsing everything already built; the viewer is for watching a part while you
change its script. Both are localhost only. Tabs, flags, multi-block parts, the full command table
and the repo layout: [docs/reference.md](docs/reference.md).

## Backup

Git does not keep every part, reference model or version snapshot. The catalog's **Backup** page
(or `scripts\library_backup.py export`) downloads them all as one ZIP, and restores it without
overwriting anything: a part that differs is restored as a copy. Parts are Python programs that run
on your computer, so only restore a ZIP from someone you trust.

## Printing

Three optional steps: `scripts\plate.py` puts the parts on the A1 bed as a 3MF,
`scripts\slice.py` slices it with Bambu Studio's command line and reports time and grams, and
`scripts\send.py` sends it to the printer (a dry run unless you add `--go`). With your agent,
the `print-setup` skill (`/print-setup <part>` in Claude Code) proposes orientation, supports and
slicer settings, and `print-issue` (`/print-issue <part> <what happened>`) diagnoses a printed part.
Details: [docs/printing.md](docs/printing.md).

## Documentation

The index, with when to read each document, is in [docs/README.md](docs/README.md).

## Use it as a library

The CAD core installs as a package, `light_cad`, so another project can load, adjust and export
parts from any folder:

```
pip install "light-cad @ git+https://github.com/Keizer55/light-cad.git@v0.1.2"
pip install "light-cad[viewer,printer] @ git+https://github.com/Keizer55/light-cad.git@v0.1.2"
```

The extras are `viewer` (`ocp-vscode`, `ocp_viewer`), `printer` (`paho-mqtt`) and `mech`
(`bd_warehouse` for threads and `py_gearworks` for gears, used from part scripts).

```python
from pathlib import Path
import light_cad

mine = Path("my_parts")  # one subfolder per part, each with a script that defines build()
module = light_cad.load_module("bracket", overrides={"WIDTH": 30}, projects_dir=mine)
light_cad.export_to(module.build(), Path("out"), "bracket")  # out/bracket.step and .stl
```

After a build, `inspect_part` reports whether it worked and what is wrong, as a
JSON-serialisable dict (validity, solids, volume, bounding box, holes, sampled minimum wall,
overhangs and warnings). It takes a shape, an assembly, a `{name: shape}` dict, or a piece id
with parameter overrides:

```python
report = light_cad.inspect_part("bracket", {"WIDTH": 30}, projects_dir=mine)
assert report["ok"], report["errors"]
print(report["blocks"][0]["volume_mm3"], report["warnings"])
```
A part's design parameters are its uppercase numeric constants; `discover_params` reads
them without running the script and `param_schema` returns them as JSON-ready dicts.
Bounds default to a heuristic (default / 10 to default * 10, flagged
`min_source`/`max_source: "heuristic"`), but a part can declare a real schema in the
parameter's comment — `CLEARANCE = 0.2  # mm, fit clearance [0.05..0.5; step 0.05]` —
or in a literal `PARAMS` dict, which also opts boolean/string parameters in and can set
`choices` and `group`. `validate_request` enforces the declared bounds, step grid and
choices.

`build_identity` gives a build a stable cache key: piece, resolved parameters
(defaults filled in), core version and a source hash of the piece folder,
combined into a SHA-256 `fingerprint` (`build_fingerprint` returns just the
key). It reads the script without running it and builds no geometry, so a
consumer can check its cache before building. `inspect_part` reports include
the identity when the target is a piece id.

`validation_status` / `validate_piece` close the review loop: they compare the
current build's fingerprint with the last build the user accepted, diff what
changed (parameters, code, critical measures, inspection), run a checklist
(builds ok and critical measures in tolerance block acceptance unless
explicitly overridden; warnings are recorded), and on acceptance pin a
snapshot plus a local acceptance record. The web catalog exposes this as the
«Revisar» panel on each part's sheet.

`export_part` exports a shape, assembly, `{name: shape}` dict or piece id
(with parameter overrides) to bytes — STL, STEP or GLB — with validated
options (ASCII STL, mesh tolerance, unit, STEP timestamp) and the metadata
to serve it: media type, filename, size and the build fingerprint the bytes
belong to. `export_bytes` returns just the bytes. Several blocks become one
labelled compound (STEP/GLB keep the names, STL merges); 3MF stays with the
plate tooling, since a plate is a bed layout, not a part export.

The web catalog also has an optional «Resistencia» panel on each part's
sheet: it embeds the external [FEAther](https://sphamba.github.io/feather/)
app (GPL-3.0, unmodified) for a browser-local strength estimate, loaded only
when the panel is opened, with an STL download for the current parameters to
drag into it. It is an estimate with safety margins, never a validation
requirement.

Parts are Python code and loading one runs it, so only load parts you trust. `scripts/`, the
catalog (`web/`) and the Bambu Studio profiles are not in the package: for those, clone the repo.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not slow"   # fast subset, before committing
.\.venv\Scripts\python.exe -m pytest                 # full suite
.\.venv\Scripts\ruff.exe check .
```

The `slow` marker covers tests that take more than a few seconds: whole-catalog builds, the
real viewer server, multi-part 3MF packing, and building/measuring the threaded calibration
coupon. The CI workflow (prepared at `docs/ci-workflow.yml`, pending activation at
`.github/workflows/ci.yml` — see the header there) runs ruff plus the fast subset on
Python 3.12 and 3.14 for every push and pull request, and the full suite weekly and on
manual dispatch.

## Cut a release

1. Bump `version` in `pyproject.toml`.
2. Merge to `main`.
3. Tag **that commit on `main`** `vX.Y.Z` and push the tag. The tag must match `version`.

## License

MIT, see [LICENSE](LICENSE). Vendored files in `web/vendor/` and the fonts in
`docs/branding/hero-wip/fonts/` keep their own licences, next to them.
