# T09 · Make light-cad installable as `light_cad`

Another project wants to use the CAD core as a versioned dependency, and today it cannot:
`common/` is not a package anyone can install, and `common/parts.py` only finds parts in
`ROOT / "projects"`, which after a `pip install` points inside `site-packages`. Measured on
2026-12-15 with a trial wheel: the import works, but `piece_ids`, `load_module` and
`validate_request` all fail. Goal: `pip install` + `from light_cad import ...` can load, adjust
and export a part **from any folder**, and a plain clone keeps working exactly as before.

The design is decided; do not change it. If a step turns out to be impossible, stop and say so.

## Do

1. **Rename** `common/` to `light_cad/` at the repo root with `git mv` (flat layout, no `src/`:
   `ROOT = Path(__file__).resolve().parents[1]` must keep meaning the repo root in a clone).
   Update every tracked Python import and module reference (`projects/`, `scripts/`, `tests/`,
   `light_cad/`) from `common` to `light_cad`. Nothing else in the part scripts changes.
   **Keep the `sys.path.insert` lines** in `projects/` and `scripts/`: they let a clone work with
   no install step, and `scripts/` modules import each other.
2. **Compatibility alias** `common/__init__.py` (new, the only file in `common/`): old parts kept
   out of git still do `from common.export import export_all`, `from common import measure`, etc.
   Each `common.X` must be the **same module object** as `light_cad.X` (register it in
   `sys.modules` and as an attribute; do not point `__path__` at the other folder, which would
   load everything twice). A short docstring says it is a deprecated alias, not shipped in the
   wheel. No warning printed.
3. **`light_cad/__init__.py`**: the public API, loaded **lazily** (module `__getattr__`, PEP 562,
   plus `__all__` and `__dir__`) so `import light_cad` does not import build123d. Export:
   `Assembly`, `Param`, `RequestError`, `piece_ids`, `discover_params`, `validate_request`,
   `load_module`, `load_part`, `load_assembly`, `cache_builders`, `part_blocks` (from `parts`),
   `export_all`, `export_to`, `export_glb` (from `export`), `create_draft`, `NewPieceError` (from
   `newpiece`) and `__version__`. `__version__` comes from `importlib.metadata`, with
   `"0+unknown"` when the package is not installed (a plain clone). `from light_cad import
   measure` (submodules) must keep working.
4. **Configurable projects folder** in `light_cad/parts.py`: a keyword-only
   `projects_dir: Path | None = None` on `piece_ids`, `_script_path`, `discover_params`,
   `validate_request`, `load_module`, `load_part`, `load_assembly`, and on `piece_facts` in
   `printfacts.py`. `None` means `ROOT / "projects"`, resolved **when called** (tests replace
   `parts.ROOT`). Pass it down every internal call; a forgotten one silently reads the wrong
   folder. If the folder does not exist, raise `FileNotFoundError` whose message names the folder
   and mentions `projects_dir`. No environment variable and no global setter: a caller may serve
   several folders from several threads. `validate_request` keeps every check it has, and the
   requested piece is still only compared against the `piece_ids` list, never used as a path.
5. **`pyproject.toml`**: `[build-system]` with setuptools, and `[project]`: name `light-cad`,
   version `0.1.0`, description, `readme`, MIT licence (SPDX string plus `license-files`; set the
   setuptools minimum that supports it), `requires-python = ">=3.12,<3.15"`, the repo URL.
   Dependencies as **ranges**: `build123d>=0.13,<0.14`, `numpy>=2.5,<3`, `pillow>=13,<14`.
   Extras: `viewer` = `ocp-vscode>=4.2,<5` and `ocp_viewer>=1.2,<2`; `printer` =
   `paho-mqtt>=2.1,<3`. Package **only** `light_cad` (not `common`, `scripts`, `projects`,
   `tests`, `web`). Replace the header comment that says light-cad is not a package. Pytest and
   ruff config stay.
6. **`requirements.txt` keeps its exact pins** (`doctor.py` and `setup.ps1` read them). Its
   comments change `common/` to `light_cad/`, and a first line says these are the tested versions
   for a clone, while the ranges are in `pyproject.toml`.
7. **Python minimum 3.12** (the pinned numpy 2.5.4 already refuses 3.11): `PYTHON_MIN` and its
   message in `scripts/doctor.py`, `$PythonMin` in `scripts/setup.ps1`, `README.md`,
   `docs/setup.md`, and the doctor tests if they assert 3.11.
8. **`.gitignore`**: add `build/` and `dist/` under Python.
9. **Living docs**: `common/…` → `light_cad/…` and `common.x` → `light_cad.x` in `AGENTS.md`,
   `README.md`, `docs/setup.md`, `docs/reference.md`, `docs/printing.md`, `docs/printer.md`,
   `docs/print-issues.md`, `docs/probes/`, `docs/roadmap.md`, `docs/tasks/IMPLEMENTER.md`,
   `printer/bambu-studio/README.md`, tracked part `README.md`s, `.env.example`, the comments and
   UI text in `web/app.js`, and the skills in `.agents/skills/` and `.claude/skills/` (the mirrors
   must stay identical). Historical records stay as written: `docs/decisions.md`,
   `docs/status.md` and the finished task cards.
10. **README**: two short sections (25 lines each at most, in English).
    - *Use it as a library*: `pip install "light-cad @ git+https://github.com/Keizer55/light-cad.git@v0.1.0"`,
      the extras, and a minimal example that loads a part from your own folder with `projects_dir`,
      changes one parameter and exports an STL. Say that parts are Python code and loading one runs
      it, so only load parts you trust. Say that `scripts/`, the catalog and the Bambu Studio
      profiles are not in the package: for those, clone the repo.
    - *Cut a release*: bump `version` in `pyproject.toml`, merge to `main`, then tag **that commit
      on `main`** `vX.Y.Z` and push the tag. The tag must match `version`.
11. **Tests**, new `tests/test_packaging.py` (fast, writing only to `tmp_path`, no network):
    - every `common.X` is `light_cad.X`, for all submodules;
    - every name in `light_cad.__all__` resolves, and `import light_cad` in a subprocess does not
      load `build123d`;
    - a small part written in `tmp_path` works through `projects_dir`: listed, parameters
      discovered, request validated, loaded with an override, measured (the size changes as
      expected) and exported to STL and GLB; a part with that name absent from the repo proves the
      folder is really used. Unknown pieces and out-of-range values are still refused;
    - a missing `projects_dir` gives the clear `FileNotFoundError`;
    - every pin in `requirements.txt` falls inside its range in `pyproject.toml` (use `tomllib` and
      `packaging`), and `requires-python` matches `PYTHON_MIN`/`PYTHON_MAX` in `doctor.py`.

## Allowed files

Those named above, plus any tracked `.py` whose only change is the import or the module name.
**Do not touch**: `docs/references.md` (has the user's uncommitted work), `docs/decisions.md`,
`docs/status.md`, `docs/tasks/README.md` (the main session updates them), `web/vendor/`, the
git-ignored parts `projects/lotus11-rear-wheel/`, `projects/lamp-fit-sample/` and their tests
(they must pass **unchanged**: they are the proof that the alias works), any value in
`tolerances.py`, any part geometry or parameter.

This repo is public: do not name any private repository in code, docs or this card; "another
project" is enough.

## Acceptance

- `.\.venv\Scripts\python.exe -m pytest` passes in full (baseline on 2026-12-15: 599 passed; takes
  about 5 minutes, so give the command a 10-minute timeout) and `.\.venv\Scripts\ruff.exe check .`
  is clean.
- `git grep -nE "(from|import) common\b" -- "*.py"` finds only `tests/test_packaging.py`, if
  anything.
- `.\.venv\Scripts\python.exe projects\calibration-fit\fit.py` and
  `scripts\render.py calibration-fit` still run from the clone, with nothing installed. Do **not**
  `pip install` the project into `.venv`.
- `pip wheel --no-deps -w <temp folder outside the repo> .` builds, and the wheel holds only
  `light_cad/` and its metadata. Remove any `build/` or `*.egg-info` it leaves in the repo.
- `git status` shows no change outside the allowed files. `git mv` and the edits stay uncommitted.

## Result

Done, uncommitted. 605 passed (full suite, incl. the git-ignored lotus11/lamp-fit tests, unchanged); ruff clean.
- `git mv common light_cad`; imports and module references changed in all tracked `.py`; `sys.path.insert` kept.
- New: `common/__init__.py` (alias), `light_cad/__init__.py` (lazy API), `tests/test_packaging.py` (6 tests).
- `light_cad/parts.py` and `printfacts.py`: keyword-only `projects_dir` everywhere, `FileNotFoundError` naming `projects_dir`.
- `pyproject.toml` (setuptools>=77), `requirements.txt` comments, `.gitignore`, Python min 3.12 (doctor.py, setup.ps1, README, docs/setup.md), README library/release sections, living docs/skills/web comments `common` -> `light_cad`.
- Checked: wheel builds outside the repo and holds only `light_cad/` + dist-info; no build/egg-info left; `fit.py` and `render.py calibration-fit` run from the clone; no `from/import common` outside the alias test.
- Doubtful: alias imports all `light_cad` submodules eagerly (skipping ones with missing optional deps), so `import common` loads build123d; reference.md tree alignment hand-fixed; `ruff format` was not run (17 files already differ from it before).
- Running `fit.py` created git-ignored exports (removed) and a local version snapshot under the ignored versions store.
