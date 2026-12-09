# Printing with Bambu Studio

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

## AI-assisted print setup and troubleshooting

Two reusable workflows (skills in `.agents/skills/` for Antigravity and Codex; `/print-setup` and
`/print-issue` slash commands in Claude Code):

- **`print-setup <part>`** (`/print-setup <part>`): the agent reads the part's spec,
  `docs/printer.md` and the geometry facts of each block as printed
  (`scripts\print_facts.py <part>`: bed contact, overhangs, holes, thin walls, tip ratio) and
  proposes orientation, supports and slicer settings, each with its reason. Nothing is written
  until you confirm; then they go to the README's "Slicer settings" table and to
  `projects\<part>\print.json`, which `slice.py` applies.
- **`print-issue <part> <what happened>`** (`/print-issue <part> <what happened>`): report a
  problem with a printed part (it does not fit, warped, strings, a hole came out small…), with a
  photo and your caliper numbers. The agent separates the likely cause (design, orientation or
  slicer, material or printer, a tolerance not yet calibrated), proposes one fix at a time and
  logs it in the part's "Print issues"; lessons that apply to other parts go to
  [print-issues.md](print-issues.md). It uses a
  [troubleshooting guide](references/fdm-troubleshooting/ATTRIBUTION.md) (CC BY 4.0).

Other open-source projects that solve similar needs, and what we took from them:
[references.md](references.md).

Bambu Studio is looked for in `C:\Program Files\Bambu Studio\`. If yours is elsewhere, set
`BAMBU_STUDIO` to the full path of `bambu-studio.exe` (see [`.env.example`](../.env.example)).
