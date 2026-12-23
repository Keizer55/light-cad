# Delegated tasks

Claude (Opus, the main session) plans, writes each task and reviews the result. The
implementation goes to an **OpenCode Go** agent (`mimo-v2.6-flash`, spends no Claude tokens) when
the task is closed and mechanical, or to the **`implementer`** subagent (Sonnet,
`.claude/agents/implementer.md`) when it needs judgement, debugging or a browser. The user decides
scope and supplies real data and measurements.

## Cycle

1. Claude writes `TNN-name.md` from `_template.md` (goal, allowed files, checkable acceptance
   criteria) and picks who does it: two clear edits → Claude, no task; a decision, security, part
   geometry or measures → Claude; closed → OpenCode; judgement, debugging, browser, several pieces
   → Sonnet. Two failed rounds in OpenCode → Sonnet; two in Sonnet → Claude.
2. It runs in the background, one task at a time per set of files:
   - **OpenCode**, from the repo root (permissions from `opencode.json`, never `--auto`):

     ```
     mkdir -p artifacts/opencode && opencode run -m opencode-go/mimo-v2.6-flash --dir . "Read docs/tasks/IMPLEMENTER.md and do docs/tasks/TNN-name.md" > artifacts/opencode/TNN.log 2>&1
     ```

   - **Sonnet**: the `implementer` subagent with `Do docs/tasks/TNN-name.md`.
3. Claude reads `## Result` and `git diff --stat` (the log only if `## Result` is missing), runs
   tests, lint and the browser, and checks the criteria; the full diff only for sensitive files.
   Small things it fixes; big ones go to a `## Review` section and the task is relaunched.
4. Each approved task gets its own commit (`TNN: …`), when the user asks for it.

## What is delegated

| OpenCode | Sonnet | Claude (not delegated) |
| --- | --- | --- |
| Catalog UI and build changes with a fixed behaviour; pure functions with fixed inputs and outputs; their tests | Debugging, several pieces at once, checking renders or the browser | Critical measures, tolerances and part geometry; decisions; security; two-line fixes |

## Tasks

| Task | Who | State |
| --- | --- | --- |
| T01 Reference images in the catalog | OpenCode (MiMo), plus a mobile tab fix by Claude | done |
| T02 Parameter groups and parameters in the URL | OpenCode (MiMo) | done |
| T03 Read and check 3D reference models (STL, STEP) | OpenCode (MiMo) | done |
| T04 «Nueva pieza»: attach 3D models | OpenCode (MiMo), plus a 422 message fix by Claude | done |
| T05 See a reference model: 4 views and its size | Sonnet (`implementer`) | done |
| T06 One-command setup and a launcher that never fails silently | Sonnet (`implementer`) | done |
| T07 README: a quickstart first, the reference in docs/ | Sonnet (`implementer`) | done |
| T08 Tests that do not depend on the pieces kept out of the public repo | Sonnet (`implementer`) | done |
| T09 Installable package, `light_cad` | Sonnet (`implementer`) | done |
| T10 Agent-agnostic `light-cad` skill | Sonnet | done, not tried with any LLM yet |
| T11 Claude 3D Builds as a probe candidate | Sonnet | done |
| T12 Shared viewer module, one block at a time, richer projects | Sonnet (`implementer`) | done, reviewed |
| T13 Strength panel: study one block, FEAther in its own tab | Sonnet (`implementer`) | done, reviewed |
| T14 Library backup to a ZIP, and restore | Sonnet (`implementer`) | done, reviewed |
