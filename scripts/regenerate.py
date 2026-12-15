"""Rebuilds one piece with other design parameters and writes the result to a folder.

This is the worker behind the catalog's `POST /api/regenerate` (scripts/serve_catalog.py), run
in its own process so a slow or broken build cannot take the server down. It reads one JSON
object from stdin, `{"piece": "<name>", "params": {"NAME": number}}`, checks it again with
`light_cad.parts.validate_request` (the caller is trusted no more than the browser is), builds the
piece with `load_module(overrides=...)` and writes GLB per block, an STL of the whole piece and
`result.json` (the blocks and the dimensions panel) into `--out`.

It never exports to the piece's exports/ folder and never writes a part script. The request
values are numbers replaced in the syntax tree; they are not interpolated into any code.

    python -I scripts/regenerate.py --out <folder>  < request.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build123d import export_stl

from light_cad import spec
from light_cad.export import STL_ANGULAR_TOLERANCE, STL_TOLERANCE, export_glb
from light_cad.parts import RequestError, cache_builders, load_module, part_blocks, validate_request

STL_NAME = "part.stl"


def regenerate(piece: str, params: dict, out: Path) -> dict:
    """Build `piece` with `params` into `out`; returns what was written to result.json."""
    piece, params = validate_request(piece, params)
    module = cache_builders(load_module(piece, overrides=params))
    shape = module.build()
    if not shape.is_valid or shape.volume <= 0:
        raise SystemExit("these values give an invalid solid")
    blocks, colors, alphas = part_blocks(module)

    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, block in blocks.items():
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", name)
        export_glb(block, out / f"{safe}.glb")
        entries.append(
            {
                "name": name,
                "glb": f"{safe}.glb",
                "color": colors.get(name),
                "alpha": alphas.get(name, 1.0),
            }
        )
    export_stl(
        shape,
        out / STL_NAME,
        tolerance=STL_TOLERANCE,
        angular_tolerance=STL_ANGULAR_TOLERANCE,
    )
    result = {
        "piece": piece,
        "params": params,
        "blocks": entries,
        "stl": STL_NAME,
        "dimensions": spec.dimensions(piece, module, shape),
    }
    # Written last: the server treats a folder with result.json as complete.
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        request = json.loads(sys.stdin.read(), parse_constant=lambda name: None)
        if not isinstance(request, dict):
            raise RequestError("request must be an object")
        regenerate(request.get("piece"), request.get("params"), args.out.resolve())
    except RequestError as error:
        raise SystemExit(f"refused: {error}") from error


if __name__ == "__main__":
    main()
