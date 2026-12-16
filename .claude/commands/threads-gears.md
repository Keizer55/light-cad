---
allowed-tools: Bash(python scripts/render.py:*), Bash(python -m pytest:*), Read, Glob, Grep, Edit, Write
description: Add a thread or a gear to a part: ask, propose printable parameters, wait, then model it with bd_warehouse or py_gearworks
---

Read and follow `.agents/skills/threads-gears/SKILL.md` for `<piece>` = `$ARGUMENTS`, applying all
rules in `AGENTS.md` and `CLAUDE.md`. If `$ARGUMENTS` is empty, list the folders under `projects/`
and ask which one and which feature (thread or gear).
