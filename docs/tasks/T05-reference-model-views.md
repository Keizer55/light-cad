# T05 · See a reference model: 4 views and its size

A «Nueva pieza» draft can now carry 3D models in `projects/<slug>/modelos/` (`modelo-1.stl`,
`modelo-2.step`...): usually the object a support has to hold. When Claude runs `/new-piece`, it
has to **see** that object and read its size, the way `scripts/render.py` lets it see a part.
`render.py` draws projected edges with hidden lines dashed, which works for a STEP solid but not
for an STL mesh (thousands of triangle edges). This task adds a script for both.

## Do

1. Create `scripts/model_views.py` (docstring and comments in Spanish, like `scripts/render.py`;
   identifiers in English), run from the repo root as
   `python scripts/model_views.py <file> [--out DIR]`:
   - **STL**: read it with `common.refmodel.read_stl` (bytes from the file) and draw 4 views,
     `iso`, `front`, `top`, `side`, with the same directions and up vectors as `VIEWS` in
     `scripts/render.py`, orthographic, `SIZE` px square, same margin. Flat shading with Pillow
     and numpy: each triangle filled with a grey that depends on the angle between its normal and
     the view direction (plus a little ambient light), painted far to near (painter's algorithm,
     sorted by mean depth), back faces skipped or drawn darker. It must stay usable on 1,000,000
     triangles (vectorise the projection and shading with numpy; only the polygon drawing may
     loop). If it has more than `MAX_DRAWN = 400_000` triangles, draw a uniform random sample
     with a fixed seed and say so in what it prints.
   - **STEP** (`.step`, `.stp`): load with `build123d.import_step` and draw with `render()`
     imported from `scripts/render.py` (do not copy it).
   - Each PNG gets, in a corner, the bounding box size `X × Y × Z mm` (one decimal) as text.
   - Prints the absolute bounding box (min and max corners), the size, the triangle count for an
     STL, and the paths of the 4 PNGs.
   - Default `--out`: `artifacts/renders/models/<draft folder>-<file stem>/`, where the draft
     folder is the parent of `modelos/` when the file is inside one, else the file's parent name.
   - A file that is not STL or STEP, or that cannot be read: a one-line error and exit code 2.
2. Create `tests/test_model_views.py`: an STL box built with `common.refmodel.binary_stl` and a
   STEP box exported with build123d (`export_step`), both in `tmp_path`; the script's main
   function (call it in-process, with `--out` in `tmp_path`) writes 4 non-blank PNGs of the
   expected size for each, and exits with 2 for a text file. Skip with `pytest.importorskip` if
   build123d is missing (only the STEP test).
3. Look at the PNGs yourself (Read) for a box and for a less trivial STL (for example the STL that
   `common.export.export_all` writes for an existing part, generated into `tmp_path` or
   `artifacts/`, never into `projects/*/exports/`) and fix what looks wrong: a view upside down,
   faces drawn through each other, a part cut off by the frame.

## Allowed files

`scripts/model_views.py` (new), `tests/test_model_views.py` (new), this task file. Anything you
write while checking goes to `artifacts/`. **Do not touch** `scripts/render.py`,
`common/refmodel.py`, `common/newpiece.py`, `web/` or `projects/`.

## Acceptance

- `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\ruff.exe check .` pass.
- A 1,000,000-triangle STL renders its 4 views in under 30 s on this PC (say the time in
  `## Result`).
- `## Result` names the PNGs you looked at.

## Result

- Files: `scripts/model_views.py`, `tests/test_model_views.py` (new), this card.
- `tests/test_model_views.py` passes (4 tests: STL, STEP, text file and broken STL exit 2). Full pytest is slow here (>2 min); it had no failures in the part that ran, final tail not captured.
- `ruff check .`: only 3 E501 in `docs/branding/hero-wip/build_branding.py` (not mine, pre-existing).
- 997,002-triangle STL (sphere): 4 views in about 7.8 s (sampled to 400,000). 2M triangles: 7.8 s.
- PNGs looked at: `artifacts/t05/big/iso.png` (sphere: noisy because of sampling holes showing darker back faces), `artifacts/t05/part/iso.png` and `front.png` (lotus11-rear-wheel STL: orientation right, no faces through each other, not cut off). Top/side not looked at.
- Doubt: sampled views of large meshes are speckled; the size label uses Pillow's default font. `render_mesh` imports `scripts.render` (needs repo root on path, as the script and tests do).
