# T14 · Back up the whole library to a ZIP, and restore it

The user wants to export all their parts as one ZIP, as a backup, and to be able to restore it. Git
does not cover it: some parts, reference models and version snapshots are not tracked.

## Do

1. `light_cad/library_backup.py`, standard library only, no build123d import.
   - `export_library(target, *, exports=False, projects_dir, versions_dir, tests_dir) -> dict` writes a
     ZIP to a path or binary file object, without loading whole files in memory:
     - `projects/<folder>/**` for every folder except `_template` (single parts, drafts without a
       script and project containers with their variants). Skip hidden entries, `__pycache__`, `*.pyc`
       and links or junctions. Skip `exports/` unless `exports=True`, which copies the files already
       there and builds nothing.
     - `versions/<piece>/**` from `artifacts/versions/`, for the pieces included.
     - `tests/test_<piece_with_underscores>.py` when it exists, for the pieces included.
     - `backup.json`: `schema: "light-cad/library-backup@1"`, UTC `created_at`, `light_cad` version, the
       list of top-level folders with kind (part, draft, project), and size and SHA-256 per file.
       No absolute path, user name or machine name anywhere in the ZIP.
   - `inspect_backup(source)` validates and returns what restoring would do, writing nothing.
   - `restore_library(source, ...)` validates everything first, then restores. Per top-level folder:
     - does not exist → restore with its name;
     - exists with the same backed-up files and contents → `unchanged`, nothing written;
     - exists and differs → a new folder `<name>-restored`, `-restored-2`, … Never overwrite, merge
       or delete an existing file. Comparison is case-insensitive, as on Windows.
     Staging goes in a hidden folder inside `projects_dir`, then `os.rename`; a failure leaves nothing
     half-written. If a template was renamed, variants *inside the restored folders* that point to it
     point to the new name. Versions and tests are restored only for a folder that kept its own name
     and only when the target does not exist; otherwise they are listed as skipped, with the reason.
   - Restoring never imports, runs or builds anything, and does not rebuild the catalog.
2. The ZIP is untrusted input. Refuse with a clear `BackupError` (with `status`): absolute paths,
   `..`, backslashes, drive letters, `:`, control characters, Windows reserved names, segments that
   start with a dot or end with a dot or space, links, encrypted entries, duplicate names (also by
   letter case), anything outside the three folders and `backup.json`, files that are missing, extra
   or whose hash differs, over 20,000 entries, 1 GiB decompressed in total or 200 MiB in one file.
   Count real bytes while reading, do not trust the declared sizes. Reuse the validators in
   `light_cad/projects.py`, `trash.py` and `newpiece.py` where they fit.
3. `scripts/library_backup.py export [--with-exports] [--out FILE]`, `inspect FILE`,
   `restore FILE [--yes]`. Export defaults to `artifacts/backups/light-cad-library-<date>-<time>.zip`.
   Without `--yes`, `restore` prints the plan and writes nothing.
4. `scripts/serve_catalog.py`: `POST /api/library/export` (JSON `{"exports": bool}`, answers the ZIP
   as a download), `POST /api/library/inspect` and `POST /api/library/restore` (body
   `application/zip`). They go through the same `Host`, `Origin`, `Sec-Fetch-Site` checks and lock as
   the other routes, check `Content-Length` before reading (limit 512 MiB), stream the body to a
   temporary file and always delete it. Update the module docstring.
5. Web, a «Backup» page (`#/backup`), linked next to Trash in the menu: a «Download library (ZIP)»
   button with an «Include generated STL and STEP files» checkbox; «Restore from a ZIP» with a file
   picker, which first shows the plan (restored, renamed, unchanged, skipped) and then asks to
   confirm. The confirmation says that parts are Python programs that run on this computer when the
   catalog is built, so only restore a ZIP from someone you trust. When done, show the result and how
   to rebuild the catalog, as the Trash page does when it restores. Names go in as text, never HTML.
   Follow the existing styles; it must work at 390 px, in light and dark.
6. Docs: `README.md` (short), one row in the `AGENTS.md` command table and one in "Where everything
   lives".

## Allowed files

`light_cad/library_backup.py`, `scripts/library_backup.py`, `scripts/serve_catalog.py`, `web/app.js`,
`web/index.html`, `web/styles.css`, `README.md`, `AGENTS.md`, new `tests/test_library_backup.py` and
the existing tests of the web menu if they list its links, this file. **Do not touch**
`web/viewer.js`, any part, `docs/status.md`, `docs/decisions.md`.

## Acceptance

- Work only in this worktree, never in the main checkout (it has the user's uncommitted work).
  Interpreter: `C:\Users\alvar\Documents\projects_git\light-cad\.venv\Scripts\python.exe`.
- Tests, all in `tmp_path`: export → restore into an empty folder gives identical bytes; restoring on
  top of the same library changes nothing; a changed part gives `-restored` and the original keeps
  its bytes; project with variants and a renamed template; drafts; versions; tests; the exports
  option; every refusal in point 2 writes nothing; a failure half-way leaves no trace; a part script
  that would create a file when imported does not run; each HTTP check.
- Do not open, list or copy credential files. Hidden files are never exported: test it with a
  harmless hidden name.
- Check in a browser if you can with `serve_catalog.py --port 3950` (3940 is the user's): download,
  plan, restore, 390 px. A restore in that check writes to this worktree's `projects/`: remove only
  what you restored. Stop what you started, by its id.
- `ruff check` on changed files; tests: the new file, catalog server, trash, versions, projects, and
  the fast suite, split in parallel parts.
- Do not commit, push or switch branch.

## Result

Files: new `light_cad/library_backup.py`, `scripts/library_backup.py`, `tests/test_library_backup.py`; edited `scripts/serve_catalog.py`, `web/{app.js,index.html,styles.css}`, `README.md`, `AGENTS.md`.
Checks: the 77 new tests and ruff on changed Python files pass; fast suite outside the card's files passes; the server/trash/versions/projects group has 1 failure,
`test_catalog.py::test_manifest_lists_real_pieces_and_skips_template` (slow; manifest lists `calibration-gear`; test and parts untouched). `ruff check .` has 10 errors in untouched files.
Browser (headless Edge, port 3950): download, plan, confirm, restore, 390 px light and dark, no page errors; the 2 restored folders were removed. Mobile nav spacing tightened (6th link clipped).
The secrets-protection hook blocked one command: a made-up hidden name in my test data looked like a credential file. Nothing ran; the test uses `.harmless` names.
To review: an `unchanged` folder still gets its missing versions/tests; an unchanged project is not repointed to a renamed template; UI copy is English like the rest of `web/`;
`zipfile._EndRecData` (private) bounds the central directory; reserved names are duplicated from `newpiece.py` (it imports Pillow); export refuses, not skips, unsafe names or over-limit files.
Doubt: export allows 1 GiB decompressed but the web restore takes ZIPs up to 512 MiB (the page says to use the script).
Not verified: real symlinks/junctions, a near-limit library, Python 3.12, other browsers, the full `pytest` run with all slow tests.
