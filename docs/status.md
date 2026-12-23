# Status

> **2026-12-19** · **Phase 2 optional (partial calibration done); phase 3 unblocked**: phase 1
> closed since 2026-10-30. On 2026-12-09 the user marked phase 2 optional because partial
> calibration is already done and current prints are coming out well. The three test pieces
> (`projects/calibration-holes/`, `calibration-clearance/` and `calibration-walls/`), the
> criterion of the probe [`fit-calibration`](probes/fit-calibration.md) with concrete values
> written before measuring, and the printer sheet with the user's data remain ready if full
> calibration is ever needed; no tolerance in `light_cad/tolerances.py` has changed from this probe
> yet. `projects/calibration-fit/` (axle holes from 1.0 to 2.0 mm) already exists, printed on
> 2026-11-01: the 1.4 mm axle fitted better in the 1.7 mm hole, and a toy-car wheel (kept out of
> this repo) uses it. It is a data point, not a decision.
> The full plan, in [roadmap.md](roadmap.md).

The only source of project status. The README links here and does not repeat it. It is updated in
the same commit that closes or opens a milestone.

## Milestones

| | Milestone | Closed | How it was verified |
| --- | --- | --- | --- |
| ✅ | Phase 0 — Repo base: build123d, `common/`, `example-box` | 2026-10-23 | `python projects\example-box\box.py` generates STEP and STL (commit `2ef32a3`) |
| ✅ | Phase 1 — Standard and automatic verification | 2026-10-30 | Structure of the standard (2026-10-23); `pytest` 8 passed, `ruff check .` clean and pre-commit installed (2026-10-24). History without secrets and `/security-audit` with no open findings (2026-10-24). Render for the agent (2026-10-24). Viewer in the browser (2026-10-25). Local web catalog (2026-10-26). Critical-measures helper `common/measure.py` (2026-10-30): `pytest` green with all the parts, render, viewer, catalog and measures |
| 🚧 | Phase 2 — Calibrate my printer | | Optional since 2026-12-09: partial calibration done and prints are coming out well; does not block phase 3; full 3-coupon probe run remains optional |
| 🔲 | Phase 3 — First useful part designed with AI | | |
| 🔲 | Phase 4 — Compare AI approaches for CAD | | |
| 🔲 | Phase 5 — Common library and catalog | | |

`✅` done · `🚧` in progress · `🔲` pending

## Open

What comes next, in order. Each line can be started tomorrow. `👤` = needs the user.

**Phase 1**

1. ✅ 2026-10-24 · Development dependencies installed; `pytest` (8 passed) and `ruff check .`
   green with no changes; `pre-commit install` done and `pre-commit run --all-files` passes.
2. ✅ 2026-10-24 · History scanned with gitleaks (the binary that pre-commit installs): 0 findings
   in 3 commits.
3. ✅ 2026-10-24 · `/security-audit light-cad`: 0 high, 0 medium, 2 low, both fixed the same day
   (pytest 9.0.3; the `.env` hook now also blocks `.env.local` and the other variants).
4. ✅ 2026-10-24 · Probe [`agent-render`](probes/agent-render.md): projected edges + Pillow is
   adopted. It ties with pyvista (15/15 features in a blind evaluation) and adds no dependencies.
5. ✅ 2026-10-24 · `scripts/render.py <part>` leaves 4 PNG in `artifacts/renders/<part>/`. Those of
   `example-box` are pixel-for-pixel identical to those of method A of the probe, which the blind
   agent described correctly (centred hole, chamfer on all edges). Test in `tests/test_render.py`.
6. ✅ 2026-10-25 · Viewer: `ocp_viewer==1.2.0` pinned in `requirements.txt`, `.claude/launch.json`
   for `preview_start` and `scripts/view.py <part>` (with `load_part` extracted to
   `common/parts.py`). Verified with a real browser (headless Chrome over CDP, screenshots in
   `artifacts/verify/`): `example-box` is seen with the centred hole and the chamfer on the edges,
   and a drag changes 11.6 % of the pixels (it rotates); with no page open it retries 5 times and
   exits with an error. The `launch.json` command serves `/viewer` with 200 at `127.0.0.1:3939` and
   the server listens only on that address; the `preview_start` panel itself could not be run from
   here.
   `/security-review` (2026-10-25) found that `ocp_viewer` does not check the origin of the WebSocket and lets any client write a file at the path it wants (`screenshot` message): a web page open in the browser could write to disk with the viewer running. Mitigated with `scripts/viewer_server.py` (only its own origin and localhost; see decisions.md), which `view.py` and `launch.json` use; `tests/test_viewer_server.py` checks it with the real server and the proof of concept no longer writes anything. `view.py --stop` only ends the pid if it is still the viewer.
7. ✅ 2026-10-26 · **Local web catalog**: `scripts/build_catalog.py` generates `artifacts/web/`
   (GLB per block with `bake_location`, 4 renders, READMEs, anatomies and `docs/` to HTML on the
   client) and `scripts/serve_catalog.py` serves it at `127.0.0.1:3940` with the stdlib
   `http.server`. SPA in `web/` (three.js and marked vendored with their licences): grid of parts,
   sheet with 3D viewer (block toggles, explode, STL/STEP downloads), anatomy illustrations in an
   iframe with `sandbox` and browsable documents. Verified with a real browser (headless Chrome
   over CDP, 13 checks and screenshots in `artifacts/verify/catalog/`); regression test of the GLB
   stacking (`test_glb_blocks_land_where_cad_says`) because of the OCP location bug. Decisions in
   [decisions.md](decisions.md).
8. ✅ 2026-10-30 · `common/measure.py`: exact measures on the solid (`size`, `thickness`,
   `gap`, `holes`, `hole_at`) to assert the critical measures from each part's test. It is used by
   `example-box` (box, through hole, wall next to the hole) and the lamp (plate hole, wall
   thickness, plate and roof, clearance of 0.1 and lip of 1.2 at both joints).
   `tests/test_measure.py` tests it on known geometry.
9. ✅ 2026-10-30 · Phase 1 closed: the whole closing criterion of the roadmap is verified.

**Prepare phases 2 and 3**

10. 🚧 2026-12-06 · `docs/printer.md`: machine (Bambu Lab A1, 256 mm, confirmed 0.4 mm nozzle,
    Textured PEI Plate, Bambu Studio 2.9.2.62), currently loaded regular PLA, and full print
    profile filled from `printer/bambu-studio/` (`slow - 0.20mm Standard @BBL A1`, `Generic PLA
    @BBL A1`, 0.20 mm layer height, 4 walls, 15 % `alignedrectilinear` infill, 0.075 mm
    elephant-foot compensation). 👤 Still missing from the user: filament brand and colour (PLA,
    PETG, translucent PLA).
11. ✅ 2026-11-04 · Phase 2 test pieces modelled and with tests (measures with `common/measure.py`):
    `projects/calibration-holes/` (holes 2 to 10 mm, vertical and horizontal),
    `projects/calibration-clearance/` (9 pin-socket pairs, 0.10 to 0.50 mm per side) and
    `projects/calibration-walls/` (walls and ribs from 0.4 to 2 mm); the criterion of the probe
    [`fit-calibration`](probes/fit-calibration.md) written with the concrete values before
    printing. `projects/calibration-fit/` was not touched (see [decisions.md](decisions.md)).
11b. 👤 *(Optional since 2026-12-09)* Print and measure with calipers, according to the probe: the three test pieces in the same
    job, 3 times, with PLA (the PETG run, separately). Fill in the probe's results sheet and the
    print log in each test piece's README. With the numbers, update
    `light_cad/tolerances.py` citing the probe, and then design the verification part (pin with
    `CLEARANCE_SLIDE` and M3 hole) that closes phase 2.
12. 👤 List of 1–3 real parts for phase 3, with what they have to fit.
13. ✅ 2026-10-27 · `/security-review` on the catalog (new JS dependencies in `web/vendor/`):
    no findings. The two follow-ups were closed on 2026-10-27: `web/vendor/` is
    verified against `npm pack` with SHA-256 and a command in `web/vendor/SOURCES.md`, and
    `serve_catalog.py` was hardened (loopback IPv4 only, own `Host` header or 403,
    clear message if the port is busy, stale-site warning with `--rebuild`). In addition
    the markdown goes through DOMPurify and the site has a favicon (no 404 on every load).
14. 👤 **Lamp fit sample** (modelled on 2026-10-30; kept out of the public repo since 2026-12-09):
    print the two rings (the receiving one, in translucent PLA) and measure with calipers what its
    README says: whether the tube goes in by hand, whether it holds and the real clearance per side.
    The result goes into the sample's README, the lamp's and the probe `fit-calibration`.
15. ✅ 2026-10-30 · Catalog: the explode moves each block away in proportion to its distance from
    the centre of the set (before, the middle and top ones moved at the same time and did not
    separate), and the sheet of each part is organised in tabs (3D model · Specification · Renders ·
    Illustrations), with its own URL per tab and per drawing
    (`#/piece/<piece>/illustrations/<drawing>`); changing tab does not reload the viewer. The
    server sends `Cache-Control: no-cache` so that a rebuild shows on reload.

**Publication**

16. ✅ 2026-12-02 · Repo prepared to go public (decision in [decisions.md](decisions.md)): MIT `LICENSE`, no private-repo names in tracked files, "private" wording that would become false removed, README status fixed. gitleaks over the whole history: 0 findings. On 2026-12-08 the user decided not to wait for phase 3 (item 17b).
17. ✅ 2026-12-06 · Deleted the three seller-copyright listing images (`projects/lamp-truncated-triangle/foto-casquillo-anuncio-*`) going forward and removed their links from the lamp README, without rewriting git history (decision in [decisions.md](decisions.md)). Also cleaned up outdated README notes, translated `.env.example` to English, fixed the table layout in `docs/decisions.md` and cleared 3 `E501` lint errors in `docs/branding/hero-wip/build_branding.py`.
17b. ✅ 2026-12-09 · Repo public at `Keizer55/light-cad`, without waiting for phase 3 (decision in [decisions.md](decisions.md), 2026-12-08). It holds a rewritten history: photo location metadata removed, the private repo name replaced and the seller's listing images dropped; 63 commits, checked from a fresh clone (no GPS in the 11 images, no private name). The old history stays in a private repository and is never pushed here. `tests/test_image_metadata.py` and a pre-commit hook keep located photos out. 👤 Still pending: `/security-audit light-cad`; the portfolio waits for the user.

**Bambu Studio**

18. ✅ 2026-12-02 · Plates and slicing from the repo (decision in [decisions.md](decisions.md)): `scripts/plate.py` (3MF on the A1 bed, each block in its print orientation; the lamp's top block upside down with `PRINT_ROTATIONS`), `--open` and the catalog's «Abrir en Bambu Studio» button, and `scripts/slice.py` (command-line slicing, time · grams · warnings). Run against the real Bambu Studio 2.9.2.62 on 2026-12-02 (item 19).
19. ✅ 2026-12-02 · Checked on the user's PC: `scripts\plate.py calibration-holes calibration-clearance calibration-walls --name calibration --open` keeps the three pieces where the 3MF puts them (confirmed by the user), and the three presets are in `printer/bambu-studio/`. The headless slice runs (it failed with code -17 until `flatten_preset` kept `from`/`inherits`); `calibration-walls` with Generic PETG gives 25 min 10 s and 5.58 g against the app's 25 min 27 s and 5.58 g; with Generic PLA, 21 min 32 s and 5.61 g.
20. ✅ 2026-12-02 · Send to the printer (stage 3): `scripts/send.py`, dry run by default, `--go` with checklist and typed confirmation, pinned certificate checked before the access code is sent, no AMS yet; `scripts/doctor.py` for the setup. 👤 To use it: LAN Only and Developer Mode on the A1, its IP, serial and access code in the local secrets file (never in chat), then a dry run, then `--trust-new-cert --go` once the slice check (19) has passed. Never run against the real printer yet.
21. ✅ 2026-12-02 · `/print-setup` and `/print-issue` (decision in [decisions.md](decisions.md)): geometry facts (`scripts/print_facts.py`), per-part `print.json` applied by `slice.py`, presets flattened from Bambu Studio's own and `--curr-bed-type` always passed, `docs/print-issues.md`, the template's "Slicer settings" and "Print issues" sections, a vendored troubleshooting guide and [references.md](references.md). Built by Sonnet agents, reviewed here.
22. 🚧 2026-12-06 · `/print-setup` applied to the 3 phase 2 calibration coupons (`print.json` with `enable_support: "0"` and `Slicer settings` in each README). 👤 Still pending: print and measure the calibration plate, and run `/print-issue` on the first real print problem. The plate type is confirmed (Textured PEI, 2026-12-02).
23. ✅ 2026-12-02 · Catalog print panel (decision in [decisions.md](decisions.md)): facts, settings, issues and «Laminar» in each piece sheet. Built by a Sonnet agent, reviewed; «Laminar» run against the real Bambu Studio on 2026-12-02, and the «Imprimir» section rearranged the same day (both actions together at the top, geometry as cards, errors in Spanish).

24. ✅ 2026-12-02 · «Nueva pieza» in the catalog (decision in [decisions.md](decisions.md)): a form (name, purpose, material, critical measures, images by picking, dropping or pasting) that writes a draft `projects/<slug>/README.md` with cleaned images through `POST /api/new-piece`, and `/new-piece <slug>` to continue it in Claude Code. Covered by `tests/test_newpiece.py` and checked in the browser (light at 1440 and 390 px, dark at 390 px and at the pane's width) against a temporary projects folder; `/security-review` with no findings (2026-12-02); the real clipboard, a real phone photo and the whole flow with a real piece are not tried yet. 👤 First real use: create a draft for the next part and run `/new-piece` on it.
25. ✅ 2026-12-04 · 3D models in «Nueva pieza» (decision in [decisions.md](decisions.md)): up to 3 STL or STEP files per draft, as the object the part holds or fits or as a design reference, in `projects/<slug>/modelos/` (not in git), and `scripts/model_views.py` so `/new-piece` sees them. Delegated as tasks T03 to T05 ([tasks](tasks/README.md)), reviewed here; covered by `tests/test_refmodel.py`, `tests/test_newpiece.py` and `tests/test_model_views.py`, checked in the browser against a temporary projects folder, `/security-review` with no findings (2026-12-04). 👤 First real use: a draft with the STL of an object you own.
26. ✅ 2026-12-09 · Local per-part version tracking (`common/versions.py`, `scripts/versions.py`, `scripts/version_preview.py`, catalog API `/api/versions*`, and «Versiones» panel in `web/app.js`; decision in [decisions.md](decisions.md)): automatic deduplicated snapshots in `artifacts/versions/<piece>/` on `export_all`, `scripts/slice.py`, and `scripts/build_catalog.py` (retaining the last 10 unpinned snapshots plus all pinned ones), parameter & code diffing, 3D amber-ghost comparison and historical STL/STEP download in the catalog, and safe restore with automatic `pre-restore` backup. Covered by `tests/test_versions.py`.
27. ✅ 2026-12-15 · Installable as a library (`light_cad`, formerly `common/`; decision in [decisions.md](decisions.md)): `pip install` from a git tag, parts loaded from any folder with `projects_dir`, `viewer` and `printer` extras, and `common` kept as an alias. Delegated as task T09 ([tasks](tasks/README.md)), reviewed here; covered by `tests/test_packaging.py`. Released as `v0.1.0` (2026-12-15): a fresh Python 3.13 environment installed it from git and exported a part from an outside folder. Not tested on Python 3.12 or Linux.
28. 🚧 2026-12-16 · **Threads and gears** ([roadmap](roadmap.md#threads-and-gears--in-progress-started-2026-12-16)): started. Library probe [`threads-gears-library`](probes/threads-gears-library.md) measured the same day (criterion written before trying): `bd_warehouse` 0.4.0 for threads, `py_gearworks` 0.0.25 for gears (the only one with backlash). Next, the `threads-gears` skill, then the `calibration-thread` and `calibration-gear` coupons designed with it (sizes approved by the user on 2026-12-16: one coarse ISO and one trapezoidal thread, nuts at 3–4 clearances; a gear pair at 2–3 backlash values). Both pinned the same day after the user's OK (`/security-review` with no findings, [decisions.md](decisions.md)). Skill `threads-gears` written the same day (`/threads-gears <part>`). Coupons `calibration-thread` (M10×1.5 and Tr12×3, 2 bolts and 8 nuts) and `calibration-gear` (module 1.5, 20/30 teeth, 3 backlash values) approved, modelled and tested on 2026-12-17; the probe [`threads-gears-coupons`](probes/threads-gears-coupons.md) has its criterion written before printing. The gear coupon lacks the approved 0.4 mm bottom relief (OCCT cannot taper the involute profile), noted in its README. 👤 Print both coupons (new printer, planned 2027-01; 1 to 3 prints each), measure, and fill the probe.

**Catalog (2026-11-04)** · ✅ Editable parameters (`POST /api/regenerate`), modelled/specified critical measures, print log and filters in the sheet. Verified with a real browser and `/security-review` with no findings (2026-11-04). Viewer: cutting plane per axis with filled section, fixed views, edges, X-ray and model size (2026-11-04, verified with a real browser). Dimensions on the model: when a critical measure with a location is chosen, it is drawn between its two measured points (`Segment` of `common/measure.py`; constants and measures from several places cannot be pointed at), with the cut and after regenerating; it is hidden with the explode (2026-11-04). Previous model when regenerating: amber ghost per block, with a checkbox, that follows the explode and the cut (no cap) and is removed with «Valores por defecto» or when changing part (2026-11-04). Light mode reviewed: the viewer background and grid now follow the system theme live (2026-11-04). Verified with headless Chrome over CDP, screenshots in `artifacts/verify/viewer-dims/`. Tab Referencias with the images that the README links, image links fixed (they gave 404), parameters grouped from 7 up and their values in the URL, which fill in the fields without regenerating (2026-11-05, with OpenCode according to `docs/tasks/`; verified with a real browser). Each card shows the part's folder name, the header shows the lamp logo, and every part has STL and STEP to download, exported by the catalog build itself (2026-12-01). `projects/example-box/` was deleted on 2026-12-01; the phase 0 and 1 rows above keep its history.
29. ✅ 2026-12-17 · Trash bin in the catalog (decision in [decisions.md](decisions.md)): «Eliminar» on a part's sheet moves `projects/<part>/` to `artifacts/trash/<part>-<timestamp>/` (outside git, never `rm`); the new «Papelera» view lists, restores (never over an existing folder) and empties it. `light_cad/trash.py`, `/api/trash*` in `scripts/serve_catalog.py`, `tests/test_trash.py`; checked in the browser against a temporary projects folder.
30. 🚧 2026-12-18 · CI and a fast test gate (workflow prepared at `docs/ci-workflow.yml`): ruff plus `pytest -m "not slow"` on Python 3.12 and 3.14 for pushes and PRs, full suite weekly and on manual dispatch. The threaded-coupon measures (`tests/test_calibration_thread.py`) and its build checks joined the `slow` tier — they were most of the suite's time and were unmarked, so the fast subset now genuinely gates (642 of 674 tests; 639 passed, 3 skipped in 228 s on a small Linux/Python 3.12 VM). The build123d API-reference generator normalises `typing.` spellings (`typing.BinaryIO`, `typing.Union[X, Y]`) so `references/api.md` is identical on Python 3.12/Linux and 3.14/Windows, and a catalog test no longer assumes the Windows-only `SO_EXCLUSIVEADDRUSE`. The GitHub App lacks workflows permission (403 on `.github/workflows/`), so no CI checks have run yet. 👤 Activate CI: move `docs/ci-workflow.yml` to `.github/workflows/ci.yml` on `main`, or grant the App workflows permission.
31. ✅ 2026-12-18 · Inspection report for library consumers (decision in [decisions.md](decisions.md)): `light_cad.inspect_part` (`light_cad/report.py`, exported lazily) takes a shape, an assembly, a `{name: shape}` dict, or a piece id with parameter overrides, and returns one JSON-serialisable dict — `ok`, per-block validity/solids/volume/bounding box/holes, print facts (sampled minimum wall, overhangs, bed contact) and warnings/errors — reusing `printfacts.block_facts` and `plate.print_shapes` instead of the ad hoc `is_valid and volume > 0` checks in scripts. Covered by `tests/test_inspect.py`, including `calibration-holes` end to end.
32. ✅ 2026-12-18 · **Explicit parameter schema** (decision in [decisions.md](decisions.md)): a part can declare real bounds/step/choices/group in the parameter comment (`[0.05..0.5; step 0.05]`) or a literal `PARAMS` dict (which also opts boolean/string parameters in); undeclared bounds keep the default /10 to *10 heuristic, flagged `min_source`/`max_source`. `Param.to_dict()` / `param_schema()` give JSON-ready schema; `validate_request` enforces bounds, step grid (refused, not snapped) and choices. `calibration-clearance` migrated as proof (defaults/geometry unchanged); `tests/test_param_schema.py`.
33. ✅ 2026-12-18 · **Release v0.1.1**: `version` bumped to `0.1.1` in `pyproject.toml`, README
    install pins pointed at `@v0.1.1` and documented the `mech` extra, and the release notes
    lived in the release PR (there is no changelog file). It covers everything since `v0.1.0`
    (2026-12-15): threads/gears with the `mech` extra and both calibration coupons, the catalog
    trash bin, the CI workflow with the fast test gate (still pending activation, item 30),
    `inspect_part` (item 31) and the explicit parameter schema (item 32). Released 2026-12-18:
    tag `v0.1.1` on `main` and the GitHub release published.

34. ✅ 2026-12-18 · **Build identity/fingerprint** (decision in [decisions.md](decisions.md)):
    `light_cad.build_identity(piece, params)` / `build_fingerprint` (`light_cad/identity.py`,
    exported lazily) return a JSON-serialisable identity — piece, resolved parameters
    (defaults filled in, coerced to declared types), core version, source hash (the
    `versions.model_fingerprint` over the piece folder's `*.py` + `print.json`) — and a
    SHA-256 `fingerprint` over a versioned canonical serialisation
    (`light-cad/build-identity@1`), for server mesh-cache/export/version-history keys.
    Computed from the syntax tree: the part script is not run and no geometry is built;
    bad requests raise `RequestError`. `inspect_part` reports carry the identity
    (additive key, `None` for shape targets). Imports from outside the piece folder
    (tolerances, build123d, mech libraries) are not hashed file by file; the core
    version is the proxy. `tests/test_identity.py`.

35. ✅ 2026-12-18 · **Review & validate flow** (decision in [decisions.md](decisions.md)):
    `light_cad.validation_status(piece, params)` / `validate_piece(...)`
    (`light_cad/validation.py`, exported lazily) tie snapshots, fingerprint and
    inspection together: state is `never-validated` / `changed-since-validated` /
    `validated` (current fingerprint vs the acceptance record in
    `artifacts/versions/<piece>/validation.json`, outside git), with a diff since
    the last validated build (parameters, code, critical measures, inspect/volume)
    and a checklist — builds/inspect ok and critical measures within tolerance are
    blocking, warnings are advisory. Accepting pins a snapshot (source `validated`)
    and records timestamp, note, parameters, inspect summary, measures and whether
    it needed an explicit override (`ValidationRefused` otherwise). The catalog
    sheet gains a «Revisar» panel (state badge, diff, checklist, note, «Validar»,
    override confirmation) via `POST /api/validation[/validate]` running
    `scripts/validate.py` in a subprocess, and the grid shows a validation badge
    from the manifest. Print-log fingerprinting is a follow-up. `tests/test_validation.py`.

36. ✅ 2026-12-18 · **Export to bytes** (decision in [decisions.md](decisions.md)):
    `light_cad.export_part(target, format, params)` / `export_bytes(...)`
    (`light_cad/export.py`, exported lazily) export a shape, assembly,
    `{name: shape}` dict or piece id with parameter overrides to STL, STEP or
    GLB bytes, with media type, filename, size, resolved options and the build
    fingerprint, for server/MCP consumers that must not manage paths. Options
    are validated per format (`ascii_format`, mesh `tolerance` /
    `angular_tolerance`, `unit`, STEP `timestamp`; inapplicable or invalid
    options raise `RequestError`, never silently ignored). Several blocks
    become one labelled compound (STEP/GLB keep names, STL merges); a piece is
    exported as modelled, not plate-arranged, and 3MF stays with the plate
    tooling. Exporters get a temporary directory that is always removed;
    blocks are deep-copied so OCCT's cached first tessellation cannot make a
    later tolerance a no-op. Same build, same bytes in all three formats (the
    STEP header timestamp is pinned by default). `tests/test_export_bytes.py`.

37. ✅ 2026-12-18 · **Release v0.1.2**: `version` bumped to `0.1.2` in `pyproject.toml`,
    README install pins point at `@v0.1.2`, merged and published the same day (tag `v0.1.2`
    on the merge commit, GitHub release marked Latest). It covers everything since `v0.1.1`
    (2026-12-18): build identity/fingerprint (item 34), the review & validate flow (item 35)
    and export to bytes (item 36).

38. ✅ 2026-12-19 · **Optional FEAther «Resistencia» panel** (decision in
    [decisions.md](decisions.md)): each part's catalog sheet has a collapsed «Resistencia
    (FEAther, opcional)» panel embedding the external FEAther app
    (https://sphamba.github.io/feather/, GPL-3.0, unmodified, no code copied) in an iframe
    whose `src` is only set on first open — nothing loads or runs unless the user opts in,
    and FEA is not part of the validation checklist and is never required. «Descargar STL
    para FEAther» (`POST /api/feather/stl`, strict body, same Host/Origin/lock defences,
    subprocess `scripts/feather_export.py`) exports the STL for the edited parameters with
    the build fingerprint in the filename, to drag into FEAther; fallback link opens it in
    a new tab. Results are estimates (FDM anisotropy caveat in the panel). Follow-ups, only
    if earned by use: generate a `.fea` study file (published spec) preconfigured from
    `print.json`, and record the safety factor against the fingerprint. Covered by
    `tests/test_feather_tab.py`. Checked in a browser on 2026-12-22 (T13): it now exports
    one block of an assembly, and FEAther opens in a new tab. Still to do: load that STL into
    FEAther and run a study.

**2026-12-23 · Library backup (T14).** The catalog's Backup page and `scripts/library_backup.py` write
every part, draft, project, local version and part test to one ZIP, and restore it without overwriting.
Checked with `tests/test_library_backup.py`, headless Edge and a round trip of the real library into a
temporary folder (75 files, identical). Not tried: a library near the 1 GiB limit.

## Parked

See the table in [roadmap.md → Parked](roadmap.md#parked): the portfolio entry (the repo itself is public since 2026-12-09, item 17b), CAD MCP server
and assemblies with motion. The web catalog was half reopened on 2026-10-26 (local exploration
done). On 2026-11-04 editable parameters, critical measures, print log and search box were added; publishing remains (see decisions.md).
