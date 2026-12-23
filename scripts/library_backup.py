"""Back up the whole part library to a ZIP, look inside one, or restore it.

    python scripts/library_backup.py export [--with-exports] [--out FILE]
    python scripts/library_backup.py inspect FILE
    python scripts/library_backup.py restore FILE [--yes]

Export writes artifacts/backups/light-cad-library-<date>-<time>.zip unless --out says otherwise,
and never overwrites a file. `restore` without --yes only prints what it would do. Parts are
Python programs that run here when the catalog is built: only restore a ZIP from someone you
trust. See light_cad/library_backup.py for what goes in the ZIP and how restoring works.
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.library_backup import (
    BACKUPS_DIR,
    BackupError,
    export_library,
    inspect_backup,
    restore_library,
)

ACTIONS = {"restored": "restore", "renamed": "restore as", "unchanged": "unchanged"}


def default_target(folder: Path = BACKUPS_DIR, now: datetime | None = None) -> Path:
    stem = f"light-cad-library-{(now or datetime.now()):%Y-%m-%d-%H%M%S}"
    target, number = folder / f"{stem}.zip", 1
    while target.exists():
        number += 1
        target = folder / f"{stem}-{number}.zip"
    return target


def print_plan(plan: dict) -> None:
    print(f"Backup of {plan['created_at']} (light-cad {plan['light_cad']})")
    for item in plan["folders"]:
        arrow = f" -> {item['target']}" if item["action"] == "renamed" else ""
        print(f"  {ACTIONS[item['action']]:<11} {item['kind']:<8} {item['name']}{arrow}")
    for storage in plan["versions"]:
        print(f"  restore     history  versions/{storage}")
    for test in plan["tests"]:
        print(f"  restore     test     tests/{test}")
    for item in plan["skipped"]:
        print(f"  skip        {item['path']}: {item['reason']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="write the ZIP")
    export.add_argument("--with-exports", action="store_true", help="include generated STL/STEP")
    export.add_argument("--out", type=Path, help="ZIP to write (must not exist)")
    commands.add_parser("inspect", help="show what restoring would do").add_argument(
        "file", type=Path
    )
    restore = commands.add_parser("restore", help="restore a ZIP (dry run without --yes)")
    restore.add_argument("file", type=Path)
    restore.add_argument("--yes", action="store_true", help="write the files")
    args = parser.parse_args(argv)

    try:
        if args.command == "export":
            target = args.out or default_target()
            if target.exists():
                raise BackupError(f"{target} already exists", 409)
            summary = export_library(target, exports=args.with_exports)
            print(
                f"{target}: {len(summary['folders'])} folders, {summary['files']} files, "
                f"{summary['bytes']} bytes"
            )
        elif args.command == "inspect" or not args.yes:
            print_plan(inspect_backup(args.file))
            if args.command == "restore":
                print("Nothing was written. Add --yes to restore (only a ZIP you trust).")
        else:
            print_plan(restore_library(args.file))
            print("Restored. Rebuild the catalog with: python scripts/build_catalog.py")
    except BackupError as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
