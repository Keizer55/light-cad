# T07 · README: a quickstart first, the reference in docs/

`README.md` is 421 lines. A newcomer meets a prerequisites table and five manual install steps,
then setup, everyday reference, LAN printing internals and the architecture tree all mixed. It
does not even say that Claude Code is needed, though the whole workflow runs through it. Goal: a
README a stranger can follow in two minutes to a working catalog and a first part, with the
detail one link away. Moving text, not rewriting the project's facts: every fact in today's
README must still exist somewhere after this task.

## Do

1. **New README order** (English, same voice as today, target ≤ 200 lines):
   1. Hero image, title, one-line pitch, status line (keep as is).
   2. **Quickstart** (new). What you need: Windows + PowerShell, Git, Python 3.11–3.14 with the
      `py` launcher (3.15 does not work: build123d 0.13 stops at 3.14), **Claude Code** (to
      design parts; link https://claude.com/claude-code), Bambu Studio optional (only to slice
      and print). Then:
      ```powershell
      git clone https://github.com/Keizer55/light-cad.git
      cd light-cad
      powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
      ```
      One short paragraph on what `setup.ps1` does (finds a supported Python, creates `.venv`,
      installs the pinned packages, turns on the gitleaks pre-commit hook, builds the catalog
      once, offers the **Light CAD** desktop and Start menu shortcut, runs `doctor.py`; safe to
      run again; flags `-Shortcut`, `-NoShortcut`, `-Minimal`, `-SkipCatalog`, `-Python 3.13`,
      `-Recreate`). Then **Your first part** in 3–4 numbered lines: double-click Light CAD →
      catalog at `http://127.0.0.1:3940` → «Nueva pieza» (fill the form, add a sketch) → open
      Claude Code in the repo folder and paste the `/new-piece <part>` it shows. Link to
      `docs/setup.md` for manual install, macOS/Linux and troubleshooting.
   3. **What it is and why** (keep).
   4. **How we work** (keep the step-by-step workflow and "Where everything goes"; it is the best
      onboarding text). Fix links that pointed to removed anchors.
   5. **Seeing the parts**: only the two commands (catalog, `view.py <part>`) with one sentence
      each, linking to `docs/reference.md` for the rest.
   6. **Printing**: 4–6 lines: plate → slice → send, the `/print-setup` and `/print-issue`
      commands, linking to `docs/printing.md`.
   7. **Documentation** (link `docs/README.md`), **License** (keep).
2. **New `docs/setup.md`**: today's whole "Setup" section, rewritten around `setup.ps1` with the
   manual steps kept as "Manual install" (venv, pip, pre-commit, `pytest` as the full check,
   `doctor.py`, `.env.example` note), the shortcut section (what it does, how to stop it, moved
   folder → rerun, remove with `install_shortcut.ps1 -Remove`), macOS and Linux, and a short
   **Troubleshooting** list: `py` not found / only 3.15; shortcut shows an error box → run
   `setup.ps1`; first launch is slow (site build); port 3940 in use (the shortcut reuses a running
   catalog); `python -m ocp_vscode` no longer opens a browser viewer.
3. **New `docs/printing.md`**: today's "Printing with Bambu Studio" section, whole, with its
   subsection on `/print-setup` and `/print-issue`.
4. **New `docs/reference.md`**: today's detailed "Seeing the parts" text (catalog tabs and
   rebuild, viewer flags, multi-block parts, why not `ocp_viewer`, `preview_start`), the
   "Everyday commands" table (add a `setup.ps1` row and `install_shortcut.ps1 -Remove`), and the
   "Architecture" tree with its closing paragraph.
5. **`docs/README.md`**: add a "Using the tools" group (or similar) with the three new documents
   and their "read it when".
6. Relative links in moved text must still resolve from their new place (e.g. `docs/printer.md`
   becomes `printer.md`, `.env.example` becomes `../.env.example`). Do not touch any other doc.

## Allowed files

`README.md`, `docs/setup.md` (new), `docs/printing.md` (new), `docs/reference.md` (new),
`docs/README.md`, this task file. **Do not touch** `CLAUDE.md`, `AGENTS.md`, scripts, code,
tests, or other docs.

## Acceptance

- `README.md` ≤ 200 lines; Quickstart is the first `##` section.
- Every relative link in the five files resolves to an existing file (check with a small script,
  not by eye; anchors inside README must match a heading).
- Every command that appears in today's README (`git show HEAD:README.md`) appears in at least
  one of the five files (check with a script over the fenced and inline `.\.venv\Scripts\...`,
  `scripts\...` and `/command` occurrences).
- `.\.venv\Scripts\python.exe -m pytest tests/test_catalog.py` passes (the catalog copies `docs/`).

## Result

- Touched: `README.md` (183 lines, Quickstart is the first `##`), new `docs/setup.md`, `docs/printing.md`, `docs/reference.md`, and `docs/README.md` (new "Using the tools" group).
- Checked with a script: all relative links and anchors in the five files resolve; every `.\.venv\Scripts\...`, `scripts\...` and `/command <part>` string from the old README (`git show HEAD:README.md`) appears in at least one of them. `pytest tests/test_catalog.py` passed.
- Not run: full pytest and ruff (no code touched).
- Doubtful: `scripts/setup.ps1` and the `-Remove` flag of `install_shortcut.ps1` do not exist yet (presumably T06). The docs describe them as the card says. Check them against the real script when T06 lands.
- Anchors in the README to the old Setup and viewer sections now point to `docs/reference.md` or `docs/setup.md`.
