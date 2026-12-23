"""PreToolUse hook: block Bash and PowerShell commands that access .env files.

`permissions.deny` rules cover the Read and Edit tools, but not the shells: commands such as
`cat .env`, `grep -r`, or `python -c "open('.env')"` bypass them. This hook closes that gap.

Blocks `.env` and any `.env.<suffix>` variant (`.env.local`, `.env.production`,
`.env.development.local`...). Allows only `.env.example` (public tracked template) and
names that are not `.env` (`.envrc`, `.environment`).

Known limitation: a command that reads the file without naming it — e.g. a recursive
`grep -r` across the repo — is not caught here. That requires filesystem-level isolation
(`sandbox.filesystem.denyRead`).

Input : Hook JSON payload on stdin.
Output: JSON with `permissionDecision=deny` if access is detected, nothing otherwise.
"""

import json
import re
import sys

# `.env` not followed by a letter or digit (excludes `.envrc`), unless it is exactly
# `.env.example`. Until 2026-10-24 the pattern disallowed a following dot, which let
# `.env.local` and `.env.production` through (light-cad audit, V2).
ENV_PATTERN = re.compile(r"\.env(?!\.example(?![a-zA-Z0-9.]))(?![a-zA-Z0-9])", re.IGNORECASE)

REASON = (
    "Access to .env is blocked by project policy (.claude/settings.json). "
    "It holds credentials. Ask the user for any needed value; to change something, "
    "tell them the exact line to edit."
)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0

    command = payload.get("tool_input", {}).get("command", "") or ""

    if ENV_PATTERN.search(command):
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": REASON,
                    }
                }
            )
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
