"""Manage local version snapshots of parts in projects/.

Snapshots live in artifacts/versions/<piece>/ (outside git) and are created automatically
on export, slice, and catalog build, or manually via this CLI / the catalog web UI.

    python scripts/versions.py list [piece]
    python scripts/versions.py save <piece> [-m "note"] [--pin] [--force]
    python scripts/versions.py diff <piece> <ver_a> [ver_b]
    python scripts/versions.py restore <piece> <ver> [--include-readme] [--no-backup] [--dry-run]
    python scripts/versions.py pin <piece> <ver>
    python scripts/versions.py unpin <piece> <ver>
    python scripts/versions.py note <piece> <ver> "text"
    python scripts/versions.py delete <piece> <ver>
    python scripts/versions.py prune [piece] [--keep N]
"""

import argparse
import sys
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.versions import (
    DEFAULT_KEEP,
    ROOT,
    VERSIONS_DIR,
    current_model_hash,
    delete_version,
    diff_versions,
    list_versions,
    prune_versions,
    record_snapshot,
    resolve_version_id,
    restore_version,
    update_version,
)


def _discover_pieces(projects_dir: Path) -> list[str]:
    if not projects_dir.is_dir():
        return []
    pieces = []
    for entry in sorted(projects_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name.startswith(("_", ".")):
            continue
        has_build = any(
            "def build(" in path.read_text(encoding="utf-8", errors="replace")
            for path in entry.glob("*.py")
            if path.is_file() and not path.is_symlink()
        )
        if has_build:
            pieces.append(entry.name)
    return pieces


def _format_changes(changes: list[dict]) -> str:
    if not changes:
        return ""
    parts = []
    for item in changes[:4]:
        unit = f" {item['unit']}" if item.get("unit") else ""
        before = "—" if item["before"] is None else f"{item['before']:g}"
        after = "—" if item["after"] is None else f"{item['after']:g}"
        parts.append(f"{item['name']}: {before}->{after}{unit}")
    if len(changes) > 4:
        parts.append(f"+{len(changes) - 4} more")
    return ", ".join(parts)


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [
        max([len(h)] + [len(row[i]) for row in rows]) for i, h in enumerate(headers)
    ]
    fmt = "  ".join(f"{{:{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def _cmd_list(args: argparse.Namespace) -> int:
    if args.piece:
        entries = list_versions(
            args.piece, versions_dir=args.versions_dir, projects_dir=args.projects_dir
        )
        if not entries:
            print(f"No versions recorded for {args.piece}.")
            return 0
        rows = [
            [
                entry["id"],
                f"v{entry['rev']}",
                entry["created_at"][:19].replace("T", " "),
                entry["source"],
                "pin" if entry.get("pinned") else "",
                "*" if entry.get("is_current") else "",
                entry.get("note") or "",
                _format_changes(entry.get("param_changes", [])),
            ]
            for entry in entries
        ]
        _print_table(
            ["ID", "Rev", "Date", "Source", "Pin", "Cur", "Note", "Changed params"],
            rows,
        )
        return 0

    pieces = _discover_pieces(args.projects_dir)
    if not pieces:
        print("No pieces found.")
        return 0
    rows = []
    for piece in pieces:
        entries = list_versions(
            piece, versions_dir=args.versions_dir, projects_dir=args.projects_dir
        )
        cur_hash = current_model_hash(piece, projects_dir=args.projects_dir)
        latest = entries[0]["id"] if entries else "—"
        pinned_count = sum(1 for e in entries if e.get("pinned"))
        dirty = (
            "modified"
            if (entries and cur_hash and not entries[0].get("is_current"))
            else "clean"
        )
        if not entries:
            dirty = "untracked"
        rows.append([piece, str(len(entries)), str(pinned_count), latest, dirty])
    _print_table(["Piece", "Versions", "Pinned", "Latest", "State"], rows)
    return 0


def _cmd_save(args: argparse.Namespace) -> int:
    result = record_snapshot(
        args.piece,
        source="manual",
        note=args.note,
        pinned=args.pin,
        force=args.force,
        projects_dir=args.projects_dir,
        versions_dir=args.versions_dir,
    )
    if result["created"]:
        print(f"Saved {result['id']} (v{result['rev']}) for {args.piece}.")
    elif result["updated"]:
        print(f"Updated metadata on current snapshot {result['id']} (no model changes).")
    else:
        print(f"No model changes since {result['id']} (use --force to save anyway).")
    return 0


def _resolve_or_die(piece: str, ref: str, versions_dir: Path) -> str:
    try:
        return resolve_version_id(piece, ref, versions_dir=versions_dir)
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error


def _cmd_diff(args: argparse.Namespace) -> int:
    ver_a = _resolve_or_die(args.piece, args.ver_a, args.versions_dir)
    ver_b = _resolve_or_die(args.piece, args.ver_b, args.versions_dir) if args.ver_b else None
    diff = diff_versions(
        args.piece,
        ver_a,
        ver_b,
        projects_dir=args.projects_dir,
        versions_dir=args.versions_dir,
    )
    print(f"Diff {diff['piece']}: {diff['from']} -> {diff['to']}")
    if diff["params"]:
        print("\nParameters:")
        rows = [
            [
                p["name"],
                "—" if p["before"] is None else f"{p['before']:g}",
                "—" if p["after"] is None else f"{p['after']:g}",
                p.get("unit", ""),
            ]
            for p in diff["params"]
        ]
        _print_table(["Name", "Before", "After", "Unit"], rows)
    else:
        print("\nParameters: no changes.")

    if diff["files"]:
        print("\nFiles:")
        for name, patch in diff["files"].items():
            print(f"\n--- {name} ---")
            print(patch.rstrip())
    else:
        print("\nFiles: no differences.")
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    ver = _resolve_or_die(args.piece, args.ver, args.versions_dir)
    if args.dry_run:
        diff = diff_versions(
            args.piece,
            ver,
            None,
            projects_dir=args.projects_dir,
            versions_dir=args.versions_dir,
        )
        print(f"[dry-run] Would restore {ver} into projects/{args.piece}/")
        if diff["params"]:
            for p in diff["params"]:
                print(f"  param {p['name']}: current={p['after']} -> snapshot={p['before']}")
        if diff["files"]:
            print("  changed files:", ", ".join(sorted(diff["files"])))
        else:
            print("  no model file differences against current working copy.")
        return 0

    res = restore_version(
        args.piece,
        ver,
        include_readme=args.include_readme,
        backup=not args.no_backup,
        projects_dir=args.projects_dir,
        versions_dir=args.versions_dir,
    )
    print(f"Restored {res['restored']} into projects/{res['piece']}/ ({', '.join(res['files'])}).")
    if res["backup_id"]:
        print(
            f"Pre-restore backup: {res['backup_id']} "
            f"(undo with: python scripts/versions.py restore {res['piece']} {res['backup_id']})"
        )
    return 0


def _cmd_pin(args: argparse.Namespace, pinned: bool) -> int:
    ver = _resolve_or_die(args.piece, args.ver, args.versions_dir)
    meta = update_version(args.piece, ver, pinned=pinned, versions_dir=args.versions_dir)
    state = "Pinned" if meta["pinned"] else "Unpinned"
    print(f"{state} {meta['id']} for {args.piece}.")
    return 0


def _cmd_note(args: argparse.Namespace) -> int:
    ver = _resolve_or_die(args.piece, args.ver, args.versions_dir)
    meta = update_version(args.piece, ver, note=args.text, versions_dir=args.versions_dir)
    print(f"Updated note on {meta['id']}: {meta['note']}")
    return 0


def _cmd_delete(args: argparse.Namespace) -> int:
    ver = _resolve_or_die(args.piece, args.ver, args.versions_dir)
    delete_version(args.piece, ver, versions_dir=args.versions_dir)
    print(f"Deleted {ver} for {args.piece}.")
    return 0


def _cmd_prune(args: argparse.Namespace) -> int:
    pieces = [args.piece] if args.piece else _discover_pieces(args.projects_dir)
    total = 0
    for piece in pieces:
        removed = prune_versions(piece, keep=args.keep, versions_dir=args.versions_dir)
        total += len(removed)
        if removed:
            print(f"{piece}: pruned {len(removed)} ({', '.join(removed)})")
    if total == 0:
        print("Nothing to prune.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--versions-dir", type=Path, default=VERSIONS_DIR, help=argparse.SUPPRESS
    )
    common.add_argument(
        "--projects-dir", type=Path, default=ROOT / "projects", help=argparse.SUPPRESS
    )

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", parents=[common], help="list versions of a piece or all")
    p_list.add_argument("piece", nargs="?", help="part folder under projects/")

    p_save = sub.add_parser("save", parents=[common], help="save a manual snapshot")
    p_save.add_argument("piece")
    p_save.add_argument("-m", "--note", default="", help="short note for this snapshot")
    p_save.add_argument("--pin", action="store_true", help="pin so auto-prune never removes it")
    p_save.add_argument("--force", action="store_true", help="save even if model is unchanged")

    p_diff = sub.add_parser("diff", parents=[common], help="compare two versions or vs current")
    p_diff.add_argument("piece")
    p_diff.add_argument("ver_a", help="snapshot id, rev (e.g. v2), or latest")
    p_diff.add_argument("ver_b", nargs="?", help="second version (default: current working copy)")

    p_restore = sub.add_parser("restore", parents=[common], help="restore a snapshot")
    p_restore.add_argument("piece")
    p_restore.add_argument("ver")
    p_restore.add_argument("--include-readme", action="store_true")
    p_restore.add_argument("--no-backup", action="store_true")
    p_restore.add_argument("--dry-run", action="store_true")

    p_pin = sub.add_parser("pin", parents=[common], help="pin a snapshot")
    p_pin.add_argument("piece")
    p_pin.add_argument("ver")

    p_unpin = sub.add_parser("unpin", parents=[common], help="unpin a snapshot")
    p_unpin.add_argument("piece")
    p_unpin.add_argument("ver")

    p_note = sub.add_parser("note", parents=[common], help="set note on a snapshot")
    p_note.add_argument("piece")
    p_note.add_argument("ver")
    p_note.add_argument("text")

    p_delete = sub.add_parser("delete", parents=[common], help="delete a snapshot")
    p_delete.add_argument("piece")
    p_delete.add_argument("ver")

    p_prune = sub.add_parser("prune", parents=[common], help="prune old unpinned snapshots")
    p_prune.add_argument("piece", nargs="?")
    p_prune.add_argument("--keep", type=int, default=DEFAULT_KEEP)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.versions_dir = args.versions_dir.resolve()
    args.projects_dir = args.projects_dir.resolve()
    try:
        if args.command == "list":
            return _cmd_list(args)
        if args.command == "save":
            return _cmd_save(args)
        if args.command == "diff":
            return _cmd_diff(args)
        if args.command == "restore":
            return _cmd_restore(args)
        if args.command == "pin":
            return _cmd_pin(args, True)
        if args.command == "unpin":
            return _cmd_pin(args, False)
        if args.command == "note":
            return _cmd_note(args)
        if args.command == "delete":
            return _cmd_delete(args)
        if args.command == "prune":
            return _cmd_prune(args)
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
