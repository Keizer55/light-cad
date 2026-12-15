"""Prints the geometry facts of a piece as it will be printed (for choosing slicer settings).

    python scripts/print_facts.py <piece> [--json]

Markdown table by default, JSON with --json. Nothing is written to disk.
"""

import argparse
import json
import sys
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.parts import piece_ids
from light_cad.printfacts import piece_facts, to_markdown


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("piece", help="folder under projects/")
    parser.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    args = parser.parse_args()

    if args.piece not in piece_ids():
        parser.error(f"unknown piece: {args.piece} (see projects/)")
    facts = piece_facts(args.piece)
    print(json.dumps(facts, indent=2) if args.json else to_markdown(facts))


if __name__ == "__main__":
    main()
