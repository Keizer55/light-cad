# Rules for delegated agents

You are an implementer (OpenCode, or the Sonnet `implementer` subagent). The main session plans,
wrote your task and will review it. Read `AGENTS.md` first: its hard rules apply to you too. Then
read your task in `docs/tasks/`.

## How you work

- Do **one task** (`docs/tasks/TNN-*.md`) and touch only the files it allows.
- Before finishing, from the repo root: `.\.venv\Scripts\python.exe -m pytest` and
  `.\.venv\Scripts\ruff.exe check .` must pass. If they do not, the task is not done.
- When you finish, add a `## Result` section at the end of the task: files touched, what you
  checked and what stays doubtful. Keep it short. **Do not commit, push or create branches.**
- If the task has a `## Review` section, it is a second round: fix what it says, then replace
  your `## Result`.
- If something in the task is ambiguous or impossible, stop and explain it in `## Result`. Do not
  widen the scope.

## Forbidden

- Reading `.env` or any `.env.*` other than `.env.example`.
- Changing `light_cad/tolerances.py`, a piece's geometry or parameters, or anything in `projects/`
  unless the task says so.
- Inventing data: measures, dates, facts, or recording anything as printed or measured. Leave a
  `TODO data:` comment instead.
- Adding dependencies, external calls or CDN resources.
- Weakening a check in `scripts/serve_catalog.py`, `light_cad/parts.py` or `light_cad/newpiece.py`, a
  validation or a test to make something pass.
- Rewriting code that is not part of the task.

## Code

- Match the surrounding code. In `web/`: vanilla JS with the `el()` helper, Spanish UI copy and
  comments, English identifiers, colours only from the CSS variables.
- Any HTML built from markdown goes through `DOMPurify`, as `renderMarkdown` does.
- Tests write only to `tmp_path`.
