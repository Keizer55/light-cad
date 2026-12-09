---
allowed-tools: Bash(python scripts/print_facts.py:*), Bash(python scripts/render.py:*), Bash(python scripts/slice.py:*), Bash(python -m pytest:*), Read, Glob, Grep, Edit, Write
description: Diagnose a problem with a printed part (fit, warp, layers, stringing, surface, size) and log the lesson
---

Read and follow `.agents/skills/print-issue/SKILL.md` for `$ARGUMENTS` (first word = `<piece>`
under `projects/`, the rest = symptom description), applying all rules in `AGENTS.md` and
`CLAUDE.md`. If the piece is missing, ask.
