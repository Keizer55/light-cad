---
allowed-tools: Bash(python scripts/render.py:*), Bash(python scripts/model_views.py:*), Bash(python scripts/print_facts.py:*), Bash(python -m pytest:*), Bash(ruff check:*), Read, Glob, Grep, Edit, Write
description: Turn a draft made in the catalog's «Nueva pieza» form into a specification, then model the part
---

Read and follow `.agents/skills/new-piece/SKILL.md` for `<slug>` = `$ARGUMENTS`, applying all
rules in `AGENTS.md` and `CLAUDE.md`. If `$ARGUMENTS` is empty, list the drafts in `projects/`
(folders with `README.md` and no `def build(` script) and ask which one.
