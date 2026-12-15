"""Lays pieces out on the Bambu Lab A1 plate and writes a ready-to-slice 3MF.

Each block goes in its print orientation, resting on the bed, packed with the others; what does
not fit goes to another plate (one 3MF per plate). With --open the 3MF opens in Bambu Studio,
where only the printer, filament and process profiles are left to pick before slicing.

    python scripts/plate.py <piece> [<piece> ...] [--name NAME] [--open]
    python scripts/plate.py calibration-holes calibration-clearance calibration-walls \
        --name calibration --open

Leaves artifacts/plates/<name>.3mf (or <name>-plate<N>.3mf). Never writes to exports/.

The catalog's "Abrir en Bambu Studio" runs it as a worker: `--request --out <folder>` reads one
JSON object from stdin, `{"piece": "<name>", "params": {"NAME": number}}`, checks it again with
`light_cad.parts.validate_request` and builds that piece with those parameters.
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.bambu import arrange_plates, open_in_studio
from light_cad.parts import ROOT, RequestError, load_module, piece_ids, validate_request
from light_cad.plate import plate_files, print_blocks

PLATES_DIR = ROOT / "artifacts" / "plates"


def make_plates(
    pieces: list[str], folder: Path, name: str, overrides: dict | None = None
) -> list[Path]:
    """Write the plates of `pieces` into `folder`; `overrides` only applies to a single piece."""
    blocks = {}
    for piece in pieces:
        module = load_module(piece, overrides=overrides if len(pieces) == 1 else None)
        blocks.update(print_blocks(module, piece))
    return plate_files(blocks, folder, name)


def _from_request(out: Path) -> tuple[str, list[Path]]:
    request = json.loads(sys.stdin.read(), parse_constant=lambda name: None)
    if not isinstance(request, dict):
        raise RequestError("request must be an object")
    piece, params = validate_request(request.get("piece"), request.get("params"))
    return piece, make_plates([piece], out, piece, params)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pieces", nargs="*", help="folders under projects/")
    parser.add_argument("--name", help="file name; default: the piece, or 'plate' for several")
    parser.add_argument("--open", action="store_true", help="open the result in Bambu Studio")
    parser.add_argument("--request", action="store_true", help="catalog worker: JSON on stdin")
    parser.add_argument("--out", type=Path, help="output folder (default artifacts/plates/)")
    args = parser.parse_args()

    if args.request:
        if args.pieces or not args.out:
            parser.error("--request takes no pieces and needs --out")
        try:
            name, paths = _from_request(args.out.resolve())
        except RequestError as error:
            raise SystemExit(f"refused: {error}") from error
    else:
        if not args.pieces:
            parser.error("name at least one piece")
        unknown = sorted(set(args.pieces) - set(piece_ids()))
        if unknown:
            parser.error(f"unknown pieces: {', '.join(unknown)} (see projects/)")
        name = args.name or (args.pieces[0] if len(args.pieces) == 1 else "plate")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            parser.error("--name: letters, digits, '-' and '_' only")
        paths = make_plates(args.pieces, (args.out or PLATES_DIR).resolve(), name)

    for path in paths:
        print(f"Plate: {path}")
    if args.open:
        if len(paths) > 1:
            arranged = arrange_plates(paths, paths[0].parent / f"{name}.3mf")
            for path in paths:
                if path != arranged:
                    path.unlink(missing_ok=True)
            open_in_studio([arranged])
            print(f"Arranged: {arranged}")
        else:
            open_in_studio(paths)
        print("Opened in Bambu Studio")


if __name__ == "__main__":
    main()
