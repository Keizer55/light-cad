# CLAUDE.md

@AGENTS.md

Read `AGENTS.md` first (imported above): all project rules, workflows, CAD skills, and commands
apply here. This file only adds Claude Code–specific delegation and tooling.

## Delegation (Opus coordinates, others implement)

See `docs/tasks/README.md`. If a development task fits on a task card (goal, allowed files,
checkable acceptance criteria), Claude writes `docs/tasks/TNN-name.md` and delegates it without
asking:
- Closed and mechanical → OpenCode Go (`opencode run` in the background).
- Needs judgement, debugging, or a browser → `implementer` subagent (Sonnet).
- Decisions, security, part geometry/measures, and two-line fixes stay with Claude.

## Claude Code commands & tools

- **Slash commands**: `/new-piece <slug>`, `/print-setup <part>`, `/print-issue <part> <symptom>`, and
  `/threads-gears <part>`
  in `.claude/commands/` wrap the canonical skills in `.agents/skills/` with Claude Code
  `allowed-tools`.
- **CAD skills**: `.claude/skills/build123d/` and `.claude/skills/fdm-part-design/` mirror
  `.agents/skills/` (kept in sync by `scripts/sync_build123d_skill.py` and verified by
  `tests/test_build123d_skill.py`).
- **Security review**: before committing changes that call external services, add dependencies, or
  read environment variables, run `/security-review`. The full-repo audit (`/security-audit light-cad`)
  is run from outside this repo.
- **Local guards & previews**: `.env` access is denied in `.claude/settings.json` and
  `.claude/hooks/block_env_access.py`; `.claude/launch.json` configures `preview_start`.

| Task | Command / Invocation |
| --- | --- |
| Delegate a card to OpenCode (Bash, background) | `mkdir -p artifacts/opencode && opencode run -m opencode-go/mimo-v2.6-flash --dir . "Read docs/tasks/IMPLEMENTER.md and do docs/tasks/TNN-name.md" > artifacts/opencode/TNN.log 2>&1` |
| Delegate a card to Sonnet | Agent with `subagent_type: "implementer"` and prompt `Do docs/tasks/TNN-name.md` |
| Security review of pending changes | `/security-review` |
