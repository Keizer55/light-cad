"""Manage local hardware and filament stock (`stock.json`).

Usage:
    python scripts/stock.py list [--kind hardware|filament] [--category CAT] [--material MAT]
                                 [--query TEXT] [--all] [--retired] [--json]
    python scripts/stock.py add --kind hardware --name "M3x8 SHCS" --category fastener
                                [--spec "DIN 912"] [--quantity "~50"]
                                [--measure "head dia=5.5:measured"]
    python scripts/stock.py update <id> [--status in_stock|low|out] [--retired|--unretire] ...
    python scripts/stock.py delete <id>
    python scripts/stock.py summary [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.stock import (
    HARDWARE_CATEGORIES,
    KINDS,
    STATUSES,
    STOCK_FILE,
    StockError,
    delete_item,
    format_markdown,
    list_stock,
    save_item,
    stock_summary,
)


def _parse_measure(raw: str) -> dict:
    if "=" not in raw:
        raise StockError(f"invalid --measure {raw!r}; expected what=mm[:measured]")
    what, rest = raw.split("=", 1)
    parts = rest.split(":")
    if len(parts) not in (1, 2):
        raise StockError(f"invalid --measure {raw!r}; expected what=mm[:measured]")
    try:
        value_mm = float(parts[0])
    except ValueError as error:
        raise StockError(f"invalid measure value in {raw!r}") from error
    measured = False
    if len(parts) == 2:
        flag = parts[1].strip().casefold()
        if flag in ("measured", "caliper", "true", "yes"):
            measured = True
        elif flag in ("nominal", "datasheet", "false", "no", ""):
            measured = False
        else:
            raise StockError(f"invalid measure flag {parts[1]!r}; use measured or nominal")
    return {"what": what.strip(), "value_mm": value_mm, "measured": measured}


def _common_args(parser: argparse.ArgumentParser, *, required_name: bool) -> None:
    parser.add_argument("--name", required=required_name)
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--quantity")
    parser.add_argument("--spec")
    parser.add_argument("--notes")
    parser.add_argument("--url")
    parser.add_argument("--category", choices=HARDWARE_CATEGORIES)
    parser.add_argument("--material")
    parser.add_argument("--brand")
    parser.add_argument("--color-name", dest="color_name")
    parser.add_argument("--color-hex", dest="color_hex")
    parser.add_argument(
        "--measure",
        action="append",
        dest="measures",
        help="what=mm or what=mm:measured (repeatable)",
    )


def _payload(args: argparse.Namespace, *, include_kind: bool = False) -> dict:
    data: dict = {}
    if include_kind:
        data["kind"] = args.kind
    for field in (
        "name",
        "status",
        "quantity",
        "spec",
        "notes",
        "url",
        "category",
        "material",
        "brand",
        "color_name",
        "color_hex",
    ):
        value = getattr(args, field, None)
        if value is not None:
            data[field] = value
    if getattr(args, "clear_measures", False):
        data["measures"] = []
    elif getattr(args, "measures", None):
        data["measures"] = [_parse_measure(raw) for raw in args.measures]
    if getattr(args, "retired", False):
        data["retired"] = True
    elif getattr(args, "unretire", False):
        data["retired"] = False
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, default=STOCK_FILE, help="path to stock.json")
    commands = parser.add_subparsers(dest="command", required=True)

    p_list = commands.add_parser("list", help="list stock items")
    p_list.add_argument("--kind", choices=KINDS)
    p_list.add_argument("--category", choices=HARDWARE_CATEGORIES)
    p_list.add_argument("--material")
    p_list.add_argument("--query")
    p_list.add_argument("--all", action="store_true", help="include out-of-stock items")
    p_list.add_argument("--retired", action="store_true", help="include retired items")
    p_list.add_argument("--json", action="store_true")

    p_add = commands.add_parser("add", help="add a stock item")
    p_add.add_argument("--kind", choices=KINDS, required=True)
    _common_args(p_add, required_name=True)

    p_update = commands.add_parser("update", help="update an existing stock item")
    p_update.add_argument("id")
    _common_args(p_update, required_name=False)
    p_update.add_argument("--clear-measures", action="store_true")
    retire = p_update.add_mutually_exclusive_group()
    retire.add_argument("--retired", action="store_true")
    retire.add_argument("--unretire", action="store_true")

    p_delete = commands.add_parser("delete", help="permanently delete a stock item")
    p_delete.add_argument("id")

    p_summary = commands.add_parser("summary", help="show available stock summary")
    p_summary.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            result = list_stock(
                stock_file=args.file,
                kind=args.kind,
                category=args.category,
                material=args.material,
                query=args.query,
                include_out=args.all,
                include_retired=args.retired,
            )
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(format_markdown(result["items"], result["counts"]), end="")
        elif args.command == "add":
            item = save_item(_payload(args, include_kind=True), stock_file=args.file)
            print(json.dumps(item, ensure_ascii=False, indent=2))
        elif args.command == "update":
            data = _payload(args)
            data["id"] = args.id
            item = save_item(data, stock_file=args.file)
            print(json.dumps(item, ensure_ascii=False, indent=2))
        elif args.command == "delete":
            print(json.dumps(delete_item(args.id, stock_file=args.file), ensure_ascii=False))
        elif args.command == "summary":
            counts = stock_summary(stock_file=args.file)
            if args.json:
                print(json.dumps(counts, ensure_ascii=False, indent=2))
            else:
                hw = f"{counts['hardware']} hardware"
                if counts["categories"]:
                    hw += f" ({', '.join(counts['categories'])})"
                fil = f"{counts['filament']} filament"
                if counts["materials"]:
                    fil += f" ({', '.join(counts['materials'])})"
                print(f"Available: {hw}; {fil}")
    except StockError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
