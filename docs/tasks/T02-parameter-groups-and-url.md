# T02 · Parameter groups and parameters in the URL

The parameters panel (`buildParams` area of `web/app.js`) is one long list, and a set of values
cannot be shared or reopened.

## Do

### 1. Groups (`web/app.js`, `web/styles.css`)

Only when a piece has **more than 6** parameters, group them in the panel. A group is the first word
of the name (`LIP_HEIGHT` and `LIP_WALL` form `LIP`) when at least 2 parameters share it. The rest go
in a final group called `General`. Groups keep the script's order, by first appearance. With 6 or
fewer parameters the panel stays exactly as it is. Regeneration, validation and reset do not change.

### 2. Values in the URL (`web/app.js`)

- Edited values go in the hash after the route, for example
  `#/piece/<id>/model?TOP_HEIGHT=70&WIDTH=20`. Only values that differ from the default appear.
  Update the hash with `history.replaceState`, so it adds no history entry and does not rebuild the
  page.
- Opening such a URL **fills the inputs only. It must not regenerate on its own**: a link must not
  start work on the server. The user still presses the regenerate button.
- Ignore names that are not parameters of that piece, and values that are not finite numbers or are
  outside the input's `min` and `max`. Never put URL text into HTML: only set `input.value` on known
  inputs.
- Route parsing must ignore the `?…` part, on every route. Switching tabs keeps it. "Valores por
  defecto" clears it. Changing piece does not carry it over.

## Allowed files

`web/app.js`, `web/styles.css`, this task file. **Do not touch** `scripts/serve_catalog.py` or
`common/parts.py`.

## Acceptance

- `pytest` and `ruff check .` pass.
- `#/piece/lamp-truncated-triangle/model?TOP_HEIGHT=70&NOPE=1&WIDTH=abc` fills `TOP_HEIGHT` with 70,
  ignores the rest, sends no `POST /api/regenerate`, and shows no console errors.
- Pieces with 6 or fewer parameters look the same as before.

## Result

**Files touched:** `web/app.js`, `web/styles.css`, this task file. Nothing else; no commits, no
branches. (`scripts/build_catalog.py` and `tests/test_catalog.py` were already modified in the
working tree by T01 and were not touched here; `artifacts/web/` was rebuilt at the end, it is
gitignored.)

**What was done:**

1. **Groups** — `groupParams()` inside `buildParams` (web/app.js:1651) returns `null` when the piece
   has 6 or fewer parameters, so the markup is byte-for-byte the old one (`.params-list` straight in
   the form). Above 6 it buckets by the first word of the name, keeps a bucket only when at least 2
   parameters share it, appends the leftovers in a final `General`, and keeps script order by first
   appearance (`Map` insertion order). Each group renders as `div.param-group` with an
   `h3.param-group-title` and its own `.params-list`; rows, inputs, ids, `collect()`, `regenerate()`
   and `restoreDefaults()` are untouched. `web/styles.css:464` adds `.params-groups` (the scroll
   stays on the container, one scrollbar for the whole card), `.params-groups .params-list` and the
   uppercase `.param-group-title` heading, only with the CSS variables already in use.
2. **Values in the URL** — new `splitQuery(hash)` (web/app.js:2061) splits `?…` from every route
   before `#anchor`, used by `route()`; `setHashQuery(query)` (web/app.js:2070) writes the query with
   `history.replaceState` and keeps a module-level `pieceQuery` next to `piecePage`. Each input's
   `input` listener now calls `setHashQuery(valuesQuery())`, which publishes only values that differ
   from the default and pass `paramNumber()` (finite and inside the input's `min`/`max` — the same
   rule the reader uses, so anything published can be re-opened). `buildParams(...).fill(query)`
   walks `URLSearchParams`, skips names that are not inputs of that piece and values that are empty,
   non-finite or out of range, sets only `input.value` on the known input and dispatches `input` so
   the row marks itself as changed; it never regenerates. On mount `pagePiece` calls `fill(query)`
   (web/app.js:1048); on a tab switch the router re-attaches the stored query with `replaceState`
   (web/app.js:2087), because the tab links are plain `href`s; leaving the piece clears `pieceQuery`
   (web/app.js:2091), so a query never crosses to another piece; the reset button reaches
   `setHashQuery("")` through its own `input` events.

**What was checked:**

- `.\.venv\Scripts\python.exe -m pytest` — 212 passed, 2 skipped; `.\.venv\Scripts\ruff.exe check .`
  — clean. Both after the last source edit.
- Headless probe (temp copy of `web/app.js` with the imports stripped, run in Node 22 against a
  minimal DOM/`location`/`history` shim, real `manifest.json`): 43 assertions, all pass — the
  acceptance URL fills `TOP_HEIGHT=70`, leaves `NOPE`/`WIDTH` out, normalises the hash to
  `…/model?TOP_HEIGHT=70` and issues no `POST /api/regenerate`; tab switch keeps the query without
  remounting the page; editing updates the hash and an out-of-range value is not published; «Valores
  por defecto» clears the query and restores defaults; another piece starts with no query; the lamp's
  groups come out `SOCKET, BULB, CABLE, LIP, SLOT, General` with all 24 parameters exactly once and
  `General` last; `example-box` (5) and a synthetic 6/7 pair confirm the threshold and the unchanged
  flat markup; `splitQuery` and `route()` ignore `?…` on `/docs`, `/doc/…#ancla` and piece routes;
  no unhandled rejections.
- `scripts/build_catalog.py` rebuilt `artifacts/web/` so the served site carries the new
  `app.js`/`styles.css`.

**What stays doubtful:**

- No real browser pass: this shell has no browser tool and the built-in browser cannot reach a
  `127.0.0.1` server started here (same limitation T01 reported), so the group headings, the single
  26 rem scroll area, light/dark colours and the 375 px layout were not seen rendered, and
  "no console errors" is asserted by the probe (no uncaught exceptions) rather than by a DevTools
  console.
- Two interpretation calls worth the reviewer's eye: (a) opening a URL with junk or default-valued
  parameters rewrites the hash to exactly the valid, non-default values (`replaceState`, no history
  entry), so URL and inputs can never diverge — the task said "fills the inputs only", so if the
  hash must be preserved verbatim this is the line to change; (b) a value that is in `min`/`max` but
  off `step` (e.g. `5.5` for an integer parameter) is published and filled, since the task lists only
  finite-ness and the `min`/`max` bounds as rejection reasons.
- With more than 6 parameters that all share one first word, the panel shows a single group instead
  of a flat list; the task conditions grouping only on the count, so this follows it literally.
