---
allowed-tools: Bash(python scripts/print_facts.py:*), Bash(python scripts/render.py:*), Bash(python scripts/slice.py:*), Bash(python -m pytest:*), Read, Glob, Grep, Edit, Write
description: Propose how to print a part (orientation, supports, slicer settings) from its facts and spec, then record it after confirmation
---

Read and follow `.agents/skills/print-setup/SKILL.md` for `<piece>` = `$ARGUMENTS`, applying all
rules in `AGENTS.md` and `CLAUDE.md`. If `$ARGUMENTS` is empty, list the folders under `projects/`
and ask which one.
