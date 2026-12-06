# T04 · «Nueva pieza»: attach 3D models (STL, STEP)

Today the «Nueva pieza» form (`pageNewPiece()` in `web/app.js`) only takes images. The user also
wants to attach 3D models: above all **the object the new part has to hold or fit** (to design a
support around it), or a ready-made design used as a reference. Claude is changing the server
(`common/newpiece.py`) in parallel to accept the field described below; this task is only the
browser side. UI copy in Spanish, identifiers in English, as the rest of `web/app.js`.

## Do

1. Constants next to `NEW_MAX_IMAGES`: `NEW_MAX_MODELS = 3`,
   `NEW_MAX_MODEL_BYTES = 25 * 1024 * 1024`, `NEW_MODEL_EXTENSIONS = [".stl", ".step", ".stp"]`,
   and raise `NEW_MAX_BODY_BYTES` to
   `40 * 1024 * 1024 + Math.ceil((NEW_MAX_MODELS * NEW_MAX_MODEL_BYTES * 4) / 3) + 1024 * 1024`.
   A model is recognised by its file-name extension (case-insensitive): browsers give no reliable
   MIME type for STL or STEP.
2. A new fieldset **«Modelos 3D (opcional)»** right after the images fieldset, built like the
   images one: a «Elegir modelos…» button over a hidden `<input type="file" multiple
   accept=".stl,.step,.stp">`, a drop zone, a `role="status"` line and a list. Hint text under the
   button (`aria-describedby`):
   «O suéltalos aquí. STL o STEP, hasta 3, de 25 MB como máximo cada uno. Sobre todo el objeto
   que la pieza tiene que sostener o con el que encaja. Un STL no tiene unidades: se asume mm.
   Se guardan en projects/<id>/modelos/ y no se suben a git (licencia y tamaño).»
3. Each model in the list (an `<ol>`, no preview image): file name, size (`fmtBytes`), a
   `<select>` «Qué es» with two options, `fit` → «Lo que la pieza sostiene o con lo que encaja»
   (the default) and `reference` → «Diseño de referencia (ideas, no se copia)», an optional caption
   input (`maxlength="200"`, label «Nota sobre el modelo N (opcional)») and a «Quitar» button with
   `aria-label="Quitar el modelo N"`. Every control has a `<label for>`.
4. Adding models: refuse with a message in the status line (and keep the others) a file whose
   extension is not in the list («solo STL o STEP»), one over 25 MB, or one beyond the third.
   Same pattern and wording style as `addFiles` for images.
5. **Routing**: a file with a model extension that arrives through the image picker, the image
   drop zone or Ctrl+V goes to the models list instead of being refused as a non-image. The
   models drop zone sends images to the image list the same way.
6. Submit: `body.models = [{ data, name, role, caption }]` with `data` from `readBase64(file)`,
   `name` the file name, `role` `"fit"` or `"reference"`, `caption` trimmed. Send the key only
   when there is at least one model. The total-size check in `collect()` counts images and
   models together; its message becomes «Las imágenes y los modelos pesan demasiado en total…».
7. `newPieceFailure`: 413 → «Las imágenes o los modelos pesan demasiado. Quita alguno o usa
   versiones más pequeñas.»; 415 → «Algún fichero no es una imagen JPEG, PNG o WebP ni un modelo
   STL o STEP. Quítalo o conviértelo.»
8. `showSaved`: count images and models from `data.files` (models are the entries that start with
   `modelos/`) and say e.g. «README.md, 2 imágenes y 1 modelo 3D», with correct singulars and
   leaving out a part that is zero.
9. Styles in `web/styles.css` only if needed, reusing the `nm-` classes and the CSS variables.

What must not change: the image behaviour, the measures, the slug checks, the request fields that
exist today, and the `fetch` headers.

## Allowed files

`web/app.js`, `web/styles.css`, this task file. **Do not touch** `common/`, `scripts/`,
`tests/`, `docs/` (other than this file) or `.claude/`.

## Acceptance

- `node --check web/app.js` passes.
- `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\ruff.exe check .` pass.
- Claude checks in the browser: models are added by picker and by drop, a `.stl` dropped on the
  image zone lands in the models list, a `.txt` is refused, the fourth model is refused, the role
  and caption reach the request body, and the image flow still works.

## Result

**Files touched:** `web/app.js`, `web/styles.css`, this file. Harness (gitignored) in
`artifacts/t04-check/`: `launch.py` (serves a copy of the site on 127.0.0.1:3942 with a temporary
projects folder, same idea as `artifacts/newpiece-check/`) and `check.mjs` (headless Chrome over
CDP).

**What I checked**

- `node --check web/app.js` → OK.
- `.\.venv\Scripts\python.exe -m pytest` → 100% pass (the first run failed to import
  `common/newpiece.py` while `common/refmodel.py` from T03 did not exist yet; it passes now).
- Headless Chrome (`chrome --headless=new --remote-debugging-port=9333` + a small CDP driver):
  **27/27 checks pass**, covering every acceptance bullet: fieldset right after the images one,
  `accept=".stl,.step,.stp"` and the hint, picker and drop add models, `.stl` dropped on the image
  zone and `.step` pasted with Ctrl+V land in the models list, `.png` dropped on the models zone
  lands in the image list, `.txt` refused on both zones, 26 MB refused, the fourth model refused
  («Ya hay 3 modelos; el sobrante no se ha añadido.»), labels/options/`aria-label`/renumbering,
  role + trimmed caption + name + data reaching `body.models` with `images`, slug/measures/material
  and the `Content-Type` header unchanged, the saved line «README.md, 2 imágenes y 1 modelo 3D.»,
  413/415 messages, the total-size message («Las imágenes y los modelos pesan demasiado en
  total…», with `fetch` never called), and no uncaught exception in the page.

**Doubtful / not mine**

- `ruff check .` reports **3 pre-existing E501** in `docs/branding/hero-wip/build_branding.py`
  (lines 3, 92, 131). They are not from this task: the file is unmodified and `git show HEAD:…`
  through the same ruff also reports them. I did not touch it because `docs/` outside this task
  file is forbidden — Claude has to either shorten those lines or exclude that path.
- The form-level `422` message («…algún dato o alguna imagen…») still speaks only of images; it was
  not in the task, so I left it.
- A file dropped on one zone that belongs to the other clears that zone's status line (it keeps the
  old text otherwise); cosmetic, the image behaviour itself is unchanged.
