# Setup

The commands are for **Windows with PowerShell**, which is what the project is used on. Run them
from the folder where you want the repo. (macOS and Linux are at the end.) The short version is
the Quickstart in the [README](../README.md#quickstart); this page has the detail.

## What you need first

| Tool | Version | Check with |
| --- | --- | --- |
| Git | any recent | `git --version` |
| Python, with the `py` launcher | **3.11 to 3.14**. 3.15 does not work yet: build123d 0.13 stops at 3.14 | `py --list` |
| An AI coding agent with image support | [Claude Code](https://claude.com/claude-code), [Antigravity](https://antigravity.google/), [OpenAI Codex](https://openai.com/codex/), or similar | picks up `AGENTS.md` and `.agents/skills/` automatically |
| Bambu Studio | optional | only to slice and print |

## Automatic setup

```powershell
git clone https://github.com/Keizer55/light-cad.git
cd light-cad
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

`setup.ps1` finds a supported Python, creates `.venv`, installs the pinned packages, turns on the
gitleaks pre-commit hook, builds the catalog once, offers the **Light CAD** desktop and Start menu
shortcut and runs `doctor.py`. It is safe to run again. Flags: `-Shortcut`, `-NoShortcut`,
`-Minimal`, `-SkipCatalog`, `-Python 3.13`, `-Recreate`.

## Manual install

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

You do not need to activate the venv: the Python commands in this repo call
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

No environment variables are needed to build, view or slice with default paths. Optional settings
(custom `BAMBU_STUDIO` path, and LAN credentials for `scripts/send.py`) are documented in
[`.env.example`](../.env.example).

## The desktop shortcut

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1
```

It creates **Light CAD** on your desktop, with the project's lamp icon. Double-clicking it
starts the [web catalog](reference.md#web-catalog--browse-parts-renders-illustrations-and-docs) in a
minimized console and opens `http://127.0.0.1:3940` in the browser as soon as it answers. The
first time it builds the site first, so the browser can take a few minutes to open.

- **To stop the catalog**, close that console (it is in the taskbar).
- **If you move or rename the repo folder**, run the setup (or this command) again: the shortcut
  points to the old path.
- **To remove it**, run `powershell -ExecutionPolicy Bypass -File .\scripts\install_shortcut.ps1 -Remove`;
  nothing else was installed.

`-ExecutionPolicy Bypass` applies only to that one run, so it works even if your policy blocks
scripts; the shortcut itself starts `scripts\catalog.ps1` the same way. Without a shortcut,
`powershell -ExecutionPolicy Bypass -File .\scripts\catalog.ps1` does the same from a terminal
(add `-Rebuild` to rebuild the site first).

## macOS and Linux

Not the main platform, but the Python side is the same. Use `python3.14 -m venv .venv` and
`.venv/bin/python` instead of `.\.venv\Scripts\python.exe`, and `/` in paths. The `.ps1`
scripts and the desktop shortcut are Windows-only; run `scripts/serve_catalog.py` instead.
One test, `test_server_reports_port_in_use`, uses a Windows-only socket option and fails there.

## Troubleshooting

- **`py` not found, or only 3.15 listed.** Install Python 3.11 to 3.14 with the `py` launcher
  (`py --list` shows what is there). 3.15 does not work: build123d 0.13 stops at 3.14.
- **The shortcut shows an error box.** The venv is missing or broken: run
  `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1`.
- **The first launch is slow.** The first time it builds the site; later launches are quick.
- **Port 3940 is in use.** Probably the catalog is already running: the shortcut reuses a running
  catalog and just opens the browser.
- **`python -m ocp_vscode` no longer opens a browser viewer.** Since `ocp_vscode` 4.2 it only is
  the measures backend; use `scripts\view.py <part>` (see [reference.md](reference.md)) or the VS
  Code extension.
