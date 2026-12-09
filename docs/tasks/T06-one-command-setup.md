# T06 · One-command setup and a launcher that never fails silently

Installing today is five manual steps (pick a Python, venv, pip, pre-commit, shortcut), and the
desktop shortcut runs `scripts/catalog.ps1` in a **minimized** console: when `.venv` is missing
the error is thrown into a window nobody sees, and on the first launch the site builds for
minutes with nothing visible. New users think it is broken. Goal: after `git clone`, one command
leaves everything ready, and the shortcut always either opens the catalog or shows why not.

## Do

1. **New `scripts/setup.ps1`** (Windows PowerShell 5.1 compatible: no `&&`, `??`, ternary).
   Run as `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1`. Steps, each printing
   one short line of what it does:
   1. Find a supported Python with the `py` launcher (`py --list` / `py -0p`): the highest of
      3.14, 3.13, 3.12, 3.11. Keep the range in two named variables at the top (`3.11`..`3.14`,
      same as `PYTHON_MIN`/`PYTHON_MAX` in `scripts/doctor.py`, with a comment saying so). If
      `py` is missing, or only unsupported versions exist (e.g. 3.15), stop with a clear message
      saying which versions work and where to get one (python.org). `-Python 3.13` forces one.
   2. Create `.venv` if it does not exist. If it exists, keep it (idempotent: a second run only
      updates packages) unless its Python is outside the range: then stop and say to rerun with
      `-Recreate`, which deletes and recreates `.venv`.
   3. `python -m pip install --upgrade pip`, then `pip install -r requirements-dev.txt`
      (`-Minimal` installs `requirements.txt` only). Stop with the pip error if it fails.
   4. If the folder is a git checkout and pre-commit is installed in the venv, run
      `pre-commit install` (gitleaks on every commit). Skip it with `-Minimal`.
   5. Build the catalog site once (`scripts/build_catalog.py`) so the first shortcut launch is
      fast; say it takes a few minutes. Skip if `artifacts/web/manifest.json` already exists, or
      with `-SkipCatalog`.
   6. Desktop shortcut: `-Shortcut` creates it, `-NoShortcut` skips it; with neither, ask
      `Create the "Light CAD" shortcut on the desktop and Start menu? [Y/n]` only when the
      session is interactive (`[Environment]::UserInteractive` and stdin not redirected);
      non-interactive default is no. Creating it calls `scripts/install_shortcut.ps1`.
   7. Run `scripts/doctor.py` and show its report. Its problems (e.g. Bambu Studio missing) do
      **not** make setup fail: Bambu Studio is optional for building and viewing.
   8. Print "Next steps": double-click Light CAD (or the `catalog.ps1` command), open Claude Code
      in this folder, and use «Nueva pieza» in the catalog then `/new-piece <part>`.
   Exit code 0 on success, non-zero when a step 1–3 fails.
2. **`scripts/install_shortcut.ps1`**: also create the same shortcut in the Start menu
   (`[Environment]::GetFolderPath("Programs")`). Add `-Remove` (deletes both, says which existed)
   and `-Folder <dir>` (create only there; for testing). Keep the icon check and behaviour.
3. **`scripts/catalog.ps1`**:
   - If the catalog already answers on `http://127.0.0.1:3940/`, just open the browser and exit
     (double-clicking twice must not fail with "port in use").
   - Any fatal error (no venv, python exits non-zero) is shown in a Windows message box
     (`System.Windows.Forms.MessageBox` or `System.Windows.MessageBox`), visible even though the
     console is minimized, with the fix (`run scripts\setup.ps1`). Not when `-NoGui` is given.
   - When `artifacts/web/manifest.json` is missing or `-Rebuild` is given, restore the console
     window (user32 `ShowWindow(GetConsoleWindow(), SW_RESTORE)`) and print that the first build
     takes a few minutes and the browser opens by itself.
   - Keep: `-Rebuild`, the browser opening as soon as the server answers, closing the console
     stops the server.
4. Do **not** change any Python code, `requirements*.txt`, `README.md` or docs (another task does
   the README). Comments in English.

## Allowed files

`scripts/setup.ps1` (new), `scripts/install_shortcut.ps1`, `scripts/catalog.ps1`, this task file.
**Do not touch** `scripts/*.py`, `common/`, `tests/`, `README.md`, `docs/` (except this file),
`requirements*.txt`, `.claude/`.

## Acceptance

- `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -NoShortcut -SkipCatalog` in
  this repo (existing `.venv`) succeeds, keeps the venv (same `pyvenv.cfg` mtime) and prints the
  doctor report and next steps. Run it twice: second run also succeeds.
- `setup.ps1 -Python 3.15` (or any unsupported version) stops with a non-zero exit and a clear
  message, without touching `.venv`.
- `install_shortcut.ps1 -Folder <scratch dir>` creates `Light CAD.lnk` there pointing to
  `catalog.ps1` with the icon; `-Remove -Folder <scratch dir>` deletes it. Do not create or
  remove anything on the real desktop or Start menu.
- `catalog.ps1` parses (`[System.Management.Automation.Language.Parser]::ParseFile` with no
  errors) and so do the other two scripts. Starting it while a catalog is already served on 3940
  opens the browser and exits 0 (check with `scripts/serve_catalog.py` running in the background,
  then stop it).
- `.\.venv\Scripts\python.exe -m pytest tests/test_doctor.py` and `.\.venv\Scripts\ruff.exe check .`
  still pass.

## Result

Files: `scripts/setup.ps1` (new), `scripts/install_shortcut.ps1`, `scripts/catalog.ps1`, this file.
Checked: all three scripts parse with 0 errors; `setup.ps1 -NoShortcut -SkipCatalog` run twice-equivalent
(once run here) exits 0, keeps `.venv` (pyvenv.cfg mtime unchanged), shows doctor and next steps;
`-Python 3.15` exits 1 with a clear message and does not touch `.venv`; `install_shortcut.ps1 -Folder`
creates `Light CAD.lnk` and `-Remove -Folder` deletes it (scratch dir only); `catalog.ps1 -NoGui` with a
server already on 3940 opens the browser and exits 0; `pytest tests/test_doctor.py` and `ruff check .` pass.
Doubtful: the message box, console restore (SW_RESTORE) and Start menu shortcut were not exercised
interactively; the missing-`.venv` path was not run. During testing `artifacts/web/` got built (gitignored
artifact). Ctrl+C or closing the console may show the error box if python exits non-zero.
