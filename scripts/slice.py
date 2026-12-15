"""Slices pieces with Bambu Studio's command line and reports time, filament and warnings.

Builds the plates as scripts/plate.py does, slices each one with the profiles exported to
printer/bambu-studio/ (see its README) and prints what Bambu Studio reports, without opening
the app. With --open the sliced file opens in Bambu Studio, ready to review and send.

    python scripts/slice.py <piece> [<piece> ...] [--name NAME] [--open] [--no-overrides]
        [--bed-type NAME]

Leaves artifacts/slices/<plate>.gcode.3mf and <plate>.report.json next to it.

A piece may carry its own process settings in projects/<piece>/print.json (see
light_cad.bambu.load_overrides): they are merged over the base process profile into
artifacts/slices/<name>.process.json for that slice. One plate is one process, so pieces with
different settings cannot share a plate. --no-overrides slices with the base profile only.

The three profiles are flattened first (inherits/include resolved from the installed Bambu
Studio, which its command line does not do). --bed-type picks the plate; the command line would
otherwise use "Cool Plate".
"""

import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.bambu import (
    BED_TYPE,
    BED_TYPES,
    KINDS,
    PROFILES,
    find_studio,
    flatten_preset,
    load_overrides,
    merged_process,
    open_in_studio,
    profile_paths,
    slice_plate,
    system_profile_dirs,
)
from light_cad.parts import ROOT, piece_ids
from light_cad.versions import VERSIONS_DIR, record_snapshot
from scripts.plate import PLATES_DIR, make_plates

SLICES_DIR = ROOT / "artifacts" / "slices"


def overrides_path(piece: str) -> Path:
    """Where a piece keeps its process settings."""
    return ROOT / "projects" / piece / "print.json"


def flatten_profiles(profiles: list[Path], studio: Path, name: str) -> list[Path]:
    """Flatten machine, process and filament into SLICES_DIR/<name>.<kind>.json; return them."""
    flat = []
    SLICES_DIR.mkdir(parents=True, exist_ok=True)
    for kind, source in zip(KINDS, profiles, strict=True):
        try:
            data = flatten_preset(source, kind, system_profile_dirs(studio, kind))
        except ValueError as error:
            raise SystemExit(f"{source.name}: {error}") from error
        out = SLICES_DIR / f"{name}.{kind}.json"
        out.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
        before = len(json.loads(source.read_text(encoding="utf-8")))
        print(f"{source.name}: {before} keys -> {len(data)} keys (flattened)")
        flat.append(out)
    return flat


def collect_overrides(pieces: list[str]) -> tuple[dict, dict]:
    """The process overrides for one plate of `pieces`, and the print.json data of each piece.

    Pieces without print.json are ignored. SystemExit when two pieces ask for different
    settings: one plate has one process.
    """
    found = {}
    for piece in pieces:
        try:
            data = load_overrides(overrides_path(piece))
        except ValueError as error:
            raise SystemExit(str(error)) from error
        if data is not None:
            found[piece] = data
    distinct = {json.dumps(data["process"], sort_keys=True) for data in found.values()}
    if len(distinct) > 1:
        raise SystemExit(
            f"{', '.join(found)} have different print.json settings and one plate has one "
            "process. Slice them separately, or use --no-overrides for the base profile."
        )
    process = next(iter(found.values()))["process"] if found else {}
    return process, found


def material_warnings(found: dict, filament: Path) -> list[str]:
    """One warning per piece whose print.json material differs from the filament profile's."""
    try:
        kind = json.loads(filament.read_text(encoding="utf-8")).get("filament_type")
    except (OSError, ValueError, AttributeError):
        return []
    if isinstance(kind, list):
        kind = kind[0] if kind else None
    return [
        f"Warning: {piece}/print.json is for {data['material']} but the filament profile is {kind}"
        for piece, data in found.items()
        if data.get("material") and kind and data["material"] != kind
    ]


def _snapshot_piece(piece: str, versions_dir: Path = VERSIONS_DIR) -> None:
    """Record a local version snapshot when `piece` exists under projects/."""
    if not (ROOT / "projects" / piece).is_dir():
        return
    snap = record_snapshot(piece, source="slice", versions_dir=versions_dir)
    if snap["created"]:
        print(f"Snapshot saved: {snap['id']} ({piece})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pieces", nargs="+", help="folders under projects/")
    parser.add_argument("--name", help="file name; default: the piece, or 'plate' for several")
    parser.add_argument("--profiles", type=Path, default=PROFILES, help="folder with the 3 JSON")
    parser.add_argument("--open", action="store_true", help="open the sliced file in Bambu Studio")
    parser.add_argument(
        "--bed-type", default=BED_TYPE, choices=BED_TYPES, help=f"default: {BED_TYPE}"
    )
    parser.add_argument(
        "--no-overrides", action="store_true", help="ignore projects/<piece>/print.json"
    )
    parser.add_argument(
        "--no-snapshot", action="store_true", help="do not record local version snapshots"
    )
    args = parser.parse_args()

    unknown = sorted(set(args.pieces) - set(piece_ids()))
    if unknown:
        parser.error(f"unknown pieces: {', '.join(unknown)} (see projects/)")
    name = args.name or (args.pieces[0] if len(args.pieces) == 1 else "plate")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        parser.error("--name: letters, digits, '-' and '_' only")

    studio = find_studio()  # fail before the build, not after it
    profiles = flatten_profiles(profile_paths(args.profiles), studio, name)
    overrides, found = ({}, {}) if args.no_overrides else collect_overrides(args.pieces)
    if overrides:
        label = f"{'+'.join(found)} print.json"
        merged_process(profiles[1], overrides, profiles[1], label)  # on top of the flattened one
        print(f"print.json ({', '.join(found)}) overrides: {json.dumps(overrides)}")
        for warning in material_warnings(found, profiles[2]):
            print(warning)
    sliced = []
    for plate in make_plates(args.pieces, PLATES_DIR, name):
        out = SLICES_DIR / f"{plate.stem}.gcode.3mf"
        reports = slice_plate(plate, out, profiles, studio, args.bed_type)
        report_path = SLICES_DIR / f"{plate.stem}.report.json"
        report_path.write_text(
            json.dumps(
                {
                    "plate": plate.name,
                    "profiles": [path.name for path in profiles],
                    "overrides": overrides,
                    "bed_type": args.bed_type,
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
    if not args.no_snapshot:
        for piece in args.pieces:
            _snapshot_piece(piece)
    if args.open:
        open_in_studio(sliced, studio)
        print("Opened in Bambu Studio")


if __name__ == "__main__":
    main()
