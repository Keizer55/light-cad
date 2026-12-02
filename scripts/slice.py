"""Slices pieces with Bambu Studio's command line and reports time, filament and warnings.

Builds the plates as scripts/plate.py does, slices each one with the profiles exported to
printer/bambu-studio/ (see its README) and prints what Bambu Studio reports, without opening
the app. With --open the sliced file opens in Bambu Studio, ready to review and send.

    python scripts/slice.py <piece> [<piece> ...] [--name NAME] [--open]

Leaves artifacts/slices/<plate>.gcode.3mf and <plate>.report.json next to it.
"""

import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

# Allows importing common/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.bambu import PROFILES, find_studio, open_in_studio, profile_paths, slice_plate
from common.parts import ROOT, piece_ids
from scripts.plate import PLATES_DIR, make_plates

SLICES_DIR = ROOT / "artifacts" / "slices"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pieces", nargs="+", help="folders under projects/")
    parser.add_argument("--name", help="file name; default: the piece, or 'plate' for several")
    parser.add_argument("--profiles", type=Path, default=PROFILES, help="folder with the 3 JSON")
    parser.add_argument("--open", action="store_true", help="open the sliced file in Bambu Studio")
    args = parser.parse_args()

    unknown = sorted(set(args.pieces) - set(piece_ids()))
    if unknown:
        parser.error(f"unknown pieces: {', '.join(unknown)} (see projects/)")
    name = args.name or (args.pieces[0] if len(args.pieces) == 1 else "plate")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        parser.error("--name: letters, digits, '-' and '_' only")

    studio = find_studio()  # fail before the build, not after it
    profiles = profile_paths(args.profiles)
    sliced = []
    for plate in make_plates(args.pieces, PLATES_DIR, name):
        out = SLICES_DIR / f"{plate.stem}.gcode.3mf"
        reports = slice_plate(plate, out, profiles, studio)
        report_path = SLICES_DIR / f"{plate.stem}.report.json"
        report_path.write_text(
            json.dumps(
                {
                    "plate": plate.name,
                    "profiles": [path.name for path in profiles],
                    "plates": [asdict(report) for report in reports],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        for report in reports:
            print(f"{plate.stem} · {report.summary()}")
        print(f"Sliced: {out}")
        sliced.append(out)
    if args.open:
        open_in_studio(sliced, studio)
        print("Opened in Bambu Studio")


if __name__ == "__main__":
    main()
