# Working in a core clone

Public repository: `https://github.com/Keizer55/light-cad`. Read its `AGENTS.md` first: its rules
win over this file. Docs, code and commits are in English. Never read `.env` files.

## Specialist skills

Load them from `.agents/skills/` in the clone:

| Skill | When |
| --- | --- |
| `new-piece` | A draft (`projects/<part>/` with a README and no script) becomes a confirmed specification, then a model |
| `fdm-part-design` | Before modelling or revising any part: script contract and verification |
| `build123d` | Before writing geometry: check names in its `references/api.md`, never guess or use CadQuery names |
| `print-setup` | Orientation and slicer settings |
| `print-issue` | A printed part has a problem |
| `threads-gears` | Threads or gears |

## Contract in short

- One part is one folder `projects/<part>/`: `README.md` (specification) and a script. Copy
  `projects/_template/`.
- The specification is written and confirmed by the user **before** the script.
- Parameters are uppercase constants with `# mm, what it is`; `build()` returns the solid without
  exporting; export only under `if __name__ == "__main__":`.
- Fits come from the specification or `light_cad/tolerances.py`; do not edit that file without a
  calibration probe.
- Check local stock (`stock.json` via `scripts/stock.py list`) before choosing fasteners, inserts,
  magnets, connectors, or filament material/colours, and prefer items in stock.
- Assert the critical measures in `tests/test_<part>.py` with `light_cad/measure.py`.

A draft that lives on the hosted service is not in the clone: read it with `get_draft` and
`get_draft_reference`, and save it under `projects/<part>/`.

## Commands

From the repository root. `<python>` is the venv's Python: `.venv\Scripts\python.exe` on Windows,
`.venv/bin/python` on Unix. Setup for each system: `docs/setup.md`.

| For | Command |
| --- | --- |
| Test one part | `<python> -m pytest -k <part>` |
| Fast tests, lint | `<python> -m pytest -m "not slow"` and `<python> -m ruff check .` |
| Four views in `artifacts/renders/<part>/` (look at every one; dashed lines are hidden edges) | `<python> scripts/render.py <part>` |
| Overhangs, bed contact, holes, walls | `<python> scripts/print_facts.py <part>` |
| Slice: time, grams, warnings (needs Bambu Studio) | `<python> scripts/slice.py <part>` |
| Views and size of an STL or STEP file | `<python> scripts/model_views.py <file>` |
| List or manage hardware & filament stock (`stock.json`) | `<python> scripts/stock.py list` · `add` · `update` · `delete` · `summary` |
| Local web catalogue | `<python> scripts/serve_catalog.py` |

Do not send anything to a printer unless the user asks.

## Templates for the hosted catalogue

The hosted catalogue does not read the clone's `projects/`. A shared template also needs
`server/examples/projects/<part>/` (`part.py` and `catalog.json`) in the separate server
repository, which is a change for its maintainers.
