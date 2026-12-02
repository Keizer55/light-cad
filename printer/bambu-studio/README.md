# Bambu Studio profiles for headless slicing

`scripts/slice.py` slices with Bambu Studio's command line, which does not read the presets you
pick in the app: it needs them as JSON files. Put three files here, with these exact names:

| File | What it is | In Bambu Studio |
| --- | --- | --- |
| `machine.json` | Printer: Bambu Lab A1, 0.4 mm nozzle | Printer preset |
| `process.json` | Process: layer height, walls, infill, elephant-foot compensation… | Process preset |
| `filament.json` | Filament: the one loaded (PLA first, PETG with its own file when it comes) | Filament preset |

They are your settings, not secrets, and they belong in git: a calibration print is only
repeatable with the same profile (see [`docs/printer.md`](../../docs/printer.md) and the
probe [`fit-calibration`](../../docs/probes/fit-calibration.md)). When you change a preset,
export it again and commit it with the date. Before the first commit, open each file and check
that it holds only print settings: no printer IP, serial number or access code (the pre-commit
secret scan is a second check, not the only one).

## How to get them

1. In Bambu Studio, select the printer, filament and process you print with, change what you
   need and **save each one as a user preset** (the save icon next to each preset).
2. Copy the three JSON files of those user presets here, renamed as in the table. Bambu Studio
   keeps them in `%APPDATA%\BambuStudio\user\<your id>\` under `machine\`, `process\` and
   `filament\` (`<your id>` is a number, or `default` if you are not signed in).
3. Run `.\.venv\Scripts\python.exe scripts\slice.py calibration-walls` and check that the time
   and grams it reports match what Bambu Studio says for the same plate.

## What `slice.py` does with them

Bambu Studio's command line does not follow `inherits` (a user preset only stores what differs
from the system preset it inherits from) and would silently slice with defaults for the rest.
So `slice.py` first **flattens** each of the three files: it looks up the parent presets by
name, in the same folder and then in the installed Bambu Studio's own profiles
(`<install>/resources/profiles/BBL/<machine|process|filament>/`), and writes complete presets to
`artifacts/slices/<name>.{machine,process,filament}.json`. It prints how many keys each had
before and after. That is why the user presets can be copied here exactly as Bambu Studio keeps
them, with no export step. A parent that cannot be found stops the slice and says where it looked.

The command line also ignores the printer's default bed type and uses "Cool Plate", so
`slice.py` always passes one: **Textured PEI Plate** by default (the A1's factory plate; not yet
confirmed in `docs/printer.md`). Change it with `--bed-type "<name>"`; the valid names are
`BED_TYPES` in `common/bambu.py`. The bed type is recorded in the `.report.json`.
