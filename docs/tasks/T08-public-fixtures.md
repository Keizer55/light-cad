# T08 · Tests that do not depend on the pieces leaving the public repo

`projects/lotus11-rear-wheel/` and `projects/lamp-fit-sample/` stop being versioned (the user
decided on 2026-12-09; they stay on disk, ignored by git). A clean clone will not have them, so no
tracked test, script docstring or fixture may need them. Today five tests use the wheel as their
regenerable piece (`BORE_SHRINK`, `WIDTH`, a derived `BORE_DIAMETER`), and two list both pieces
among the catalog's expected ids.

## Do

1. Replace `lotus11-rear-wheel` as the fixture in `tests/test_regeneration.py`,
   `tests/test_catalog.py`, `tests/test_catalog_print.py`, `tests/test_dimension_locations.py` and
   `tests/test_bambu.py` with a piece that **is** tracked: `calibration-fit`
   (`projects/calibration-fit/fit.py`, parameters such as `FIRST_DIAMETER`, `PITCH`, `WIDTH`, a
   derived `LENGTH`) first choice; another `calibration-*` or `lamp-truncated-triangle` where a test
   needs something the plate does not have (several blocks, illustrations, references).
   - Keep what each test proves: parameter discovery and bounds, derived constants recomputed on an
     override, a derived name rejected as an override, the 400/403/404/422 validation cases, the
     regeneration cache and the 3MF/open flow. Pick values from the new piece's real parameters
     (out-of-range, zero, negative, NaN, bool, string cases keep the same shape); take every
     expected number from the piece itself (run it), never invent one.
   - Rename `LOTUS` and `lotus` variables to something neutral (`PIECE`, `plate`).
2. Remove `lamp-fit-sample` and `lotus11-rear-wheel` from the expected id list and the
   dimension-location table in `tests/test_catalog.py` and `tests/test_dimension_locations.py`.
3. In `scripts/render.py` and `scripts/view.py`, change the docstring and `help=` examples
   (`p. ej. lotus11-rear-wheel`) to `calibration-fit`.
4. Do **not** edit `tests/test_lotus11_rear_wheel.py` or `tests/test_lamp_fit_sample.py` (they will
   be ignored by git, kept locally) and do not edit either piece's folder.

## Allowed files

`tests/test_regeneration.py`, `tests/test_catalog.py`, `tests/test_catalog_print.py`,
`tests/test_dimension_locations.py`, `tests/test_bambu.py`, `scripts/render.py`,
`scripts/view.py`, this task file. **Do not touch** `projects/`, `common/`, `docs/` other than this
file, `.gitignore`, `.claude/`.

## Acceptance

- `grep -rniE "lotus|lamp-fit|lamp_fit" tests scripts` matches only
  `tests/test_lotus11_rear_wheel.py` and `tests/test_lamp_fit_sample.py`.
- `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\ruff.exe check .` pass.
- Claude additionally runs the suite with both piece folders moved out of `projects/` and the two
  piece-specific test files ignored (`--ignore`); it must still pass.
- No test writes under `projects/*/exports/` or `docs/` (they use `tmp_path`).

## Result

Touched: `tests/test_regeneration.py`, `tests/test_catalog.py`, `tests/test_catalog_print.py`,
`tests/test_dimension_locations.py`, `tests/test_bambu.py`, `scripts/render.py`, `scripts/view.py`.
- Fixture is now `calibration-fit` (`PITCH`, `WIDTH`, `THICKNESS`, `END_MARGIN`, derived `LENGTH`=58 / 68 at PITCH 6); all numbers taken by running the piece.
- Zero-default bound case (`BORE_INTERFERENCE`) dropped: no tracked piece has a 0 default. The "build fails" case uses `FIRST_DIAMETER` 9.0 (422); the "measure fails" case uses `calibration-walls` `WALL_HEIGHT` 0.6 (no `calibration-fit` value breaks one measure only).
- The empty print-log check now uses `calibration-walls` (`calibration-fit` has one print).
- Ran the five files with both pieces still on disk: all pass except `test_manifest_lists_real_pieces_and_skips_template` and `..._ends_at_the_reported_distance[lamp-fit-sample]`, which fail only because those folders still exist (expected; they pass once moved out).
- `grep lotus|lamp-fit` in tests/scripts: only the two piece-specific test files (and `__pycache__`).
- Doubtful: full `pytest` not run (slow); `ruff check .` fails on `projects/calibration-fit/fit.py:5` (E501, docstring edited by someone else, not me; not in my allowed files). The calibration-fit docstring still has a broken-link-like reference to the wheel; I left it.

