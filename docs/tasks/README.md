# Delegated tasks

Claude writes each task and reviews the result. MiMo v2.6 flash, through OpenCode, does the
mechanical work. The user decides scope and supplies real data and measurements.

## Cycle

1. Claude writes `TNN-name.md`: goal, allowed files and checkable acceptance criteria.
2. The agent runs in this repo, one task at a time per set of files:
   `opencode run -m opencode-go/mimo-v2.6-flash "Read AGENTS.md and do docs/tasks/TNN-name.md"`.
3. Claude reviews the diff, tests, lint, the page in a browser and the criteria, then fixes small
   things or returns the task with notes.
4. Each approved task gets its own commit, when the user asks for it.

## What is delegated

| Delegated | Not delegated |
| --- | --- |
| Catalog UI and build changes with a fixed behaviour | Critical measures, tolerances and part geometry |
| Tests for those changes | Decisions between alternatives, and security reviews |

## Tasks

| Task | State |
| --- | --- |
| T01 Reference images in the catalog | done (MiMo, plus a mobile tab fix by Claude) |
| T02 Parameter groups and parameters in the URL | done (MiMo) |
