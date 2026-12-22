# T13 · Strength panel: study one block, FEAther in its own tab

The «Strength (FEAther, optional)» panel (`buildFeatherPanel` in `web/app.js`,
`POST /api/feather/stl`, `scripts/feather_export.py`) was tried in a browser for the first time on
2026-12-22 with `lamp-truncated-triangle`. It loads and downloads, but the STL merges the four
blocks of the lamp into one mesh although they are printed separately, so a study of that file
describes none of them. The embedded frame is about 520 px wide, too narrow to work in.
FEAther has no way to receive a file from another page: the user drops the STL by hand.

## Do

1. `light_cad/export.py`, `export_part`: new keyword `block: str | None = None`. With a name, only
   that block is exported, where it sits in the assembly, and `blocks` in the result lists only it.
   An unknown name raises `RequestError` that lists the valid names. `None` behaves exactly as
   today, byte for byte. The build identity stays that of the whole piece.
2. `POST /api/feather/stl`: optional `block` key (string). `piece` and `params` stay required and any
   other key is still a 400. A non-string or unknown block is a 4xx with a clear message, never a
   500. The worker passes it to `export_part`; the filename becomes
   `<piece>-<block>-<fingerprint12>.stl`. Block names come from part scripts: keep only
   `[A-Za-z0-9_-]` in the filename. Without a block the filename does not change.
3. Panel, for pieces with more than one block (`piece.blocks`): a labelled «Block to study» select.
   It starts at the block isolated in the viewer («Show» row), if any, and follows later isolation
   changes until the user picks one in the select. With nothing isolated it has an empty
   «Choose a block…» choice and the download asks for one. Do not offer the merged assembly. Say in
   one line that blocks are printed separately and studied one at a time. Single-block pieces show
   no select and send no `block`.
4. Panel: «Open FEAther in a new tab» becomes the main way in, next to the download button. The
   embed stays, but only after pressing a secondary «Show it here» button, so opening the panel no
   longer contacts the external site. Keep `rel="noopener noreferrer"` and
   `referrerpolicy="no-referrer"`.
5. Correct the steps text: download the STL, open FEAther, drop the file, units are mm; choose
   material, print orientation, walls and infill; set supports and loads; run and read the safety
   factor. Keep the warning that results are estimates and layers are the weak direction.
6. The download took 38 s for the lamp: while it runs, say that it can take up to a minute.

Interface text is in English, like the rest of `web/`.

## Allowed files

`light_cad/export.py`, `scripts/feather_export.py`, `scripts/serve_catalog.py`, `web/app.js`,
`web/styles.css`, `tests/test_feather_tab.py`, the existing test file that covers `export_part`,
this task file. **Do not touch** `web/viewer.js` (byte copy in another repository), `projects/`,
`light_cad/tolerances.py`, `docs/status.md`, `docs/decisions.md`, `.agents/`, `.claude/`.

## Acceptance

- Work only in this worktree. Use the main checkout's interpreter by absolute path
  (`C:\Users\alvar\Documents\projects_git\light-cad\.venv\Scripts\python.exe`) with this folder as
  the current directory, and check that `light_cad.__file__` points here.
- Tests: one block of a multi-block piece is smaller than the assembly and equals exporting that
  shape alone; unknown block; default bytes unchanged; the endpoint with and without `block`, bad
  type, extra key; filename sanitising; no frame is created by just opening the panel.
- `ruff check` passes on the files changed. Tests for `export` and `feather` pass, then
  `pytest -m "not slow"`. Split long runs into independent parts at the same time.
- Do not start a server on 3939 or 3940 (the user's). Do not commit, push or switch branch.

## Result

2026-12-22. All six points done.
- Files: `light_cad/export.py`, `scripts/feather_export.py`, `scripts/serve_catalog.py`, `web/app.js`, `web/styles.css`, `tests/test_feather_tab.py`, `tests/test_export_bytes.py`, this card.
- `ruff check` passes on the changed files (two older long lines in `serve_catalog.py` wrapped). `ruff check .` still shows 10 errors in files not touched.
- Export and feather tests: 31 passed. `pytest -m "not slow"` in 4 parallel parts: 1 failure, `test_bambu.py` open-in-studio 403 case (`ConnectionAbortedError`, route not edited); passed when rerun with its file.
- Real worker: `calibration-holes` with no block, `part`, and unknown (422); lamp `bottom` block STL (8384 bytes, whole lamp 50184). `light_cad` imported from this worktree.
- Panel tested only in node with a DOM stand-in: not seen in a browser (layout, styles, download, embed, real viewer isolation).
- Full suite (slow tests) not run. No server on 3939/3940 started.
- Doubt: the select lists `piece.blocks` from the manifest; if edited parameters changed the block names, the list would not update.
