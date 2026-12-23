"""Verify .env protection hooks and rules for Claude Code (.claude/) and OpenCode."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLAUDE_SETTINGS = ROOT / ".claude" / "settings.json"
CLAUDE_HOOK = ROOT / ".claude" / "hooks" / "block_env_access.py"
OPENCODE_CONFIG = ROOT / "opencode.json"

BLOCKED_STRINGS = (
    ".env",
    ".env.local",
    ".env.production",
    ".env.development.local",
    "cat .env",
    "type .env.local",
    "python -c \"open('.env')\"",
    "C:\\repo\\.env",
    "Get-Content .\\.env",
    "type .ENV",
)

ALLOWED_STRINGS = (
    ".env.example",
    "cat .env.example",
    ".envrc",
    ".environment",
    "README.md",
    "pytest -k lamp",
    "$env:PATH",
)


def _run_hook(script: Path, payload: dict | str) -> subprocess.CompletedProcess:
    stdin_text = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(script)],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
    )


def test_claude_and_opencode_configs_protect_env():
    settings = json.loads(CLAUDE_SETTINGS.read_text(encoding="utf-8"))
    guard = settings["hooks"]["PreToolUse"][0]
    assert {"Bash", "PowerShell"} <= set(guard["matcher"].split("|"))
    claude_cmd = guard["hooks"][0]["command"]
    assert "block_env_access.py" in claude_cmd
    assert CLAUDE_HOOK.is_file()
    deny_rules = settings["permissions"]["deny"]
    assert "Read(./.env)" in deny_rules
    assert "Edit(./.env)" in deny_rules

    opencode = json.loads(OPENCODE_CONFIG.read_text(encoding="utf-8"))
    read_perm = opencode["permission"]["read"]
    assert read_perm["*.env"] == "deny"
    assert read_perm["*.env.*"] == "deny"
    assert read_perm["*.env.example"] == "allow"
    assert opencode["permission"]["bash"]["*.env*"] == "deny"


@pytest.mark.parametrize("text", BLOCKED_STRINGS)
def test_claude_hook_blocks_env_commands(text):
    res = _run_hook(CLAUDE_HOOK, {"tool_input": {"command": text}})
    assert res.returncode == 0
    out = json.loads(res.stdout)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("text", ALLOWED_STRINGS)
def test_claude_hook_allows_non_secret_commands(text):
    res = _run_hook(CLAUDE_HOOK, {"tool_input": {"command": text}})
    assert res.returncode == 0
    assert res.stdout.strip() == ""
