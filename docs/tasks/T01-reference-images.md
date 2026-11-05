# T01 · Reference images in the catalog

A piece's sketches and photos cannot be seen in the catalog. The lamp's README
(`projects/lamp-truncated-triangle/README.md`) links 8 images as plain links. The build copies them
to `parts/<piece>/`, but `fixLinks` in `web/app.js` leaves those links relative to the site root, so
all 8 return 404. No tab shows them as images.

## Do

### 1. Fix the links (`web/app.js`)

In `fixLinks`, a relative link whose path ends in an image extension (`.jpg`, `.jpeg`, `.png`,
`.gif`, `.webp`, `.avif`, `.svg`, in any case) gets `href` set to `resolveHref(base, path)`, keeping
any `#anchor`. The branches for `.py`, documents, pieces and `.md` do not change.

### 2. List the references in the manifest (`scripts/build_catalog.py`)

`build_piece` adds `"references"` to its entry: a list of
`{"path": "parts/<piece>/<relative path>", "name": "<relative path>"}`. Use the images that
`_readme_assets` finds, without duplicates, in README order, and only those inside the piece folder
(the ones `_copy_readme` copies). A piece with none gets an empty list.

### 3. "Referencias" tab (`web/app.js`, `web/styles.css`)

- On the piece page, add a `Referencias` tab after `Renders`, built the same way as the existing
  tabs, with its own route `#/piece/<id>/references`. **A piece with no references has no tab.**
- Show each image in a responsive grid, reusing the classes of the Renders tab if they fit. Each
  image has `loading="lazy"`, a useful `alt`, its file name as a visible caption, and is a link that
  opens the original in a new tab with `rel="noopener"`.
- Show a count on the tab if the Ilustraciones tab shows one, built the same way.
- No horizontal overflow at 375 px, and readable in light and dark themes.

### 4. Tests (`tests/test_catalog.py`)

- `lamp-truncated-triangle` lists 8 references, including `boceto.jpg`, and each `path` exists in the
  built site.
- `lotus11-rear-wheel` has `references == []`.

## Allowed files

`scripts/build_catalog.py`, `tests/test_catalog.py`, `web/app.js`, `web/styles.css`, this task file.

## Acceptance

- `pytest` and `ruff check .` pass.
- After `.\.venv\Scripts\python.exe scripts\build_catalog.py`, the lamp's 8 links in Especificación
  respond 200 with an image type, and `#/piece/lamp-truncated-triangle/references` shows 8 images,
  including the two `.avif`.
- The Lotus wheel page has no Referencias tab, and the other tabs behave as before.

## Result

**Files touched:** `scripts/build_catalog.py`, `tests/test_catalog.py`, `web/app.js`,
`web/styles.css`, this task file. Nothing else; no commits, no branches.

**What was done:**

1. `fixLinks` (web/app.js:103): a relative link whose path ends in an image extension
   (case-insensitive `IMAGE_LINK` regex) now gets `href = resolveHref(base, path)` plus its
   `#anchor`, before the doc/piece/`.md` branches, which are unchanged.
2. `build_piece` (scripts/build_catalog.py:156): adds `"references"`, a deduplicated
   README-order list of `{"path": "parts/<piece>/<relative>", "name": "<relative>"}` built from
   `_readme_assets`, keeping only assets inside the piece folder (the same ones `_copy_readme`
   copies, same `relative_to` try/except). A piece with none gets `[]`.
3. `Referencias` tab after `Renders` (web/app.js): own pane `buildReferences` with route
   `#/piece/<id>/references`, reusing the `.renders` grid classes; each image has
   `loading="lazy"`, a Spanish `alt` with the piece title, the file name in `figcaption`, and
   wraps a link with `target="_blank" rel="noopener"`. Visibility and count go through shared
   `tabVisible`/`tabCount` helpers used by both the tab list and `show()`, so a piece with no
   references has no tab (and its `.../references` route falls back to Modelo, like
   Ilustraciones). `web/styles.css`: `overflow-wrap: anywhere` on `.renders figcaption` (long
   file names at 375 px) and block/hover styling for the link around the image.
4. `test_manifest_lists_reference_images`: lamp has 8 references including `boceto.jpg`, no
   duplicates, every `path` exists in the built site; lotus has `references == []`.

**What was checked:**

- `.\.venv\Scripts\python.exe -m pytest` — all pass (2 pre-existing skips);
  `.\.venv\Scripts\ruff.exe check .` — clean. Both after the last source edit.
- `.\.venv\Scripts\python.exe scripts\build_catalog.py` rebuilt `artifacts/web/`;
  manifest shows lamp `references` = 8 (incl. both `.avif`) and lotus `[]`.
- Served the built site with `scripts/serve_catalog.py` on 127.0.0.1:3941 and probed the 8
  `parts/lamp-truncated-triangle/…` paths: all `200` with `image/jpeg`, `image/avif` or
  `image/png` (server stopped afterwards).

**What stays doubtful:**

- The visual acceptance items could not be verified live: the built-in browser cannot open a
  localhost server started from this shell, so the references grid, the count badge, the
  375 px layout and light/dark rendering were not seen in a real browser. The tab logic is the
  same mechanism as the existing Ilustraciones tab, and the grid/caption reuse `.renders`
  styles that already work in both themes — but a manual `scripts/serve_catalog.py` pass over
  `#/piece/lamp-truncated-triangle/references` and the Lotus page is still worth doing.
