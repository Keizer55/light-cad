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

> **To check on the first run (2026-12-02, written without access to Bambu Studio).** A user
> preset only stores what differs from the system preset it `inherits` from. Whether the
> command line resolves that inheritance by itself depends on the Bambu Studio version. If
> `slice.py` fails with a missing setting, use **File → Export → Export Preset Bundle** and
> take the three JSON out of the bundle instead, and note here which way worked and the version.
