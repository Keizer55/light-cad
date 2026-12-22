# T12 · Shared viewer module, one block at a time, and richer projects

The hosted server (`light-cad-server/web-viewer/`) has a weaker 3D viewer than this catalog, and this
catalog has a weaker projects view than the server. The user wants both to match. This card does the
core side: the viewer becomes a standalone module the server can copy byte for byte, assemblies can be
explored one block at a time, and projects gain what the server already shows.

The UI copy in `web/` is English today (the "Spanish" note in `IMPLEMENTER.md` is out of date).

## Do

### 1. Extract the viewer to `web/viewer.js`

- Move `createViewer`, `buildViewControls`, the block row (checkboxes, swatches, Explode) that
  `pagePiece` builds inline, and the constants and helpers only they use. `app.js` imports them.
- The module must not depend on `app.js`, the manifest or the router. It imports only `three` and
  `three/addons/`. Small shared helpers (`el`, `fmtNumber`, `plural`) may be exported from it and
  imported by `app.js`, so there is one definition.
- Theme: read `document.documentElement.dataset.theme` and keep listening to `theme-changed`.
- A block is `{ name, color, alpha, glb }` here. Also accept `{ name, color, alpha, object }`, where
  `object` is an already loaded `THREE.Object3D` in metres (glTF units), because the server gets one
  GLB with a named node per block. `color` may be missing: then keep the material's own colour and
  opacity. The caller keeps no ownership of `object`; the viewer disposes it.
- No behaviour change for a single-block part, dimensions, section cut, ghost, edges or X-ray.

### 2. One block at a time

Only when there are two or more blocks:

- Next to the block row, a segmented control labelled "Show": `All`, then one button per block, with
  `aria-pressed`. Previous and Next buttons step through the blocks and wrap. It must wrap to several
  lines, not overflow, with many blocks and at 360 px.
- Isolating a block shows only that block at its own position (Explode is ignored and its slider is
  disabled), hides the rest including their ghost, edges and caps, and frames the camera on it keeping
  the current direction. Iso, Front, Top, Side, Reset, the grid height and the section cut (range and
  caps) work on what is visible. `THREE.Box3.setFromObject` counts invisible objects, so compute the
  box from visible blocks.
- The status line shows the block's name and its own size in mm. `All` restores the assembly, the
  previous checkboxes and the previous Explode value, and frames it.
- The checkboxes stay for showing several blocks. Using one while isolated leaves isolation.
- Double-click on a block in the canvas isolates it; double-click on it again, or `Esc`, returns to
  `All`. Keys `[` and `]` go to the previous and next block. Shortcuts do nothing while typing in a
  field or with a dialog open. Mention them in the status line or a `title`, briefly.
- Isolation survives regenerating with other parameters if the block still exists; otherwise `All`.
- Critical-dimension overlay: leave isolation when the user picks a dimension.

### 3. Projects

- Project cards show images of their parts (up to 4 thumbnails, a clear placeholder when empty). Look
  at `buildProjectCard` and `card-previews.js` in `../light-cad-server/web-viewer/` for the result to
  match; reuse this catalog's own card styles.
- The Projects page has a search field, by project name and description, with an empty result state.
- The Parts page can filter by project: a select with "All projects", each project and "No project",
  hidden when there are no projects. "Clear filters" and the filter count include it. The text search
  also matches the project name.

## Allowed files

`web/viewer.js` (new), `web/app.js`, `web/styles.css`, `tests/test_catalog.py` or a new
`tests/test_web_viewer_module.py`, and this task file. If `scripts/build_catalog.py` copies `web/` from
a fixed file list, add `viewer.js` there and nothing else. **Do not touch** `projects/` (it has the
user's uncommitted work), `light_cad/`, `scripts/serve_catalog.py`, `docs/` other than this card, nor
anything in `../light-cad-server/`.

## Acceptance

- `.\.venv\Scripts\python.exe -m pytest -m "not slow"` and `.\.venv\Scripts\ruff.exe check .` pass.
  Report failures that come from the uncommitted lamp work instead of fixing them.
- A test asserts that `viewer.js` imports only `three` modules and is part of the built catalog.
- `node --check` passes on both files (as ES modules).
- Browser check with headless Chrome against your own server on port 3951, never the user's on 3940.
  Use `lamp-truncated-triangle` (4 blocks) and a single-block part: isolate each block, step, cut on
  each axis while isolated, X-ray, explode then isolate then `All`, `Esc`, double-click, regenerate,
  both themes, 1280 and 360 px, no console errors. Do not save, create, edit or delete any project or
  part: stop at opening dialogs. Screenshots go to `artifacts/t12/`; look at them.
- Stop only processes you started. Do not commit.

## Result

- Files: `web/viewer.js` (new), `web/app.js`, `web/styles.css`, `tests/test_web_viewer_module.py` (new), this card. Nothing committed; lamp files untouched.
- `viewer.js` exports `createViewer`, `buildViewControls`, `buildBlockControls`, `isolationKey`, `el`, `svgEl`, `fmtNumber`, `plural`. The server needs the `.viewer-*`, `.seg`, `.swatch` and `.dim-*` CSS too.
- `pytest -m "not slow"` passes on a clean run (2 skips). An earlier run had `test_regeneration.py` failures (120 s timeouts under load, WinError 10053 on rejected POSTs): flaky, not from `web/`.
- `ruff check .` FAILS with 12 errors, all in files this card does not touch (`light_cad/`, `scripts/`, two tests); ruff is clean on the new test. `node --check` passes.
- Headless Chrome on 3951 (site built in the scratchpad): isolate/step/`[` `]`/AltGr/Esc/double-click, cuts, X-ray, explode and restore, checkboxes, dimension pick, themes, 360/1280, single block, `object` blocks, projects search/filter; dialog only opened. Shots in `artifacts/t12/`.
- Doubtful: real regeneration timed out (504), so survival/fallback after it was checked with a stubbed `/api/regenerate` reusing the same GLBs. Thumbnails for 2-4 parts were checked with an in-memory fake manifest.
- Doubtful: `object` blocks cannot be auto-ghosted on the next `loadBlocks` (already consumed). Without `color`, the swatch takes the material's colour.
- Choice: framing, grid and cut now ignore checkbox-hidden blocks in `All` too.
