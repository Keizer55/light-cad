"""Builds GLB, STEP, and STL files for a stored version snapshot into an output folder.

Worker behind the catalog's `POST /api/versions/preview`, run in an isolated `python -I`
subprocess so a slow or broken historical script cannot take the server down. Reads one JSON
object from stdin (`{"piece": "<name>", "version_id": "<id>"}`) and writes `result.json` last.

    python -I scripts/version_preview.py --out <folder> [--versions-dir <folder>] < request.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Allows importing light_cad/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.export import export_glb, export_to
from light_cad.parts import RequestError, cache_builders, part_blocks, piece_ids
from light_cad.versions import VERSION_ID_RE, VERSIONS_DIR, load_version_module


def preview_version(
    piece: object,
    version_id: object,
    out: Path,
    *,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Build `version_id` of `piece` into `out`; return what was written to result.json."""
    if not isinstance(piece, str) or piece not in piece_ids():
        raise RequestError("unknown piece", 404)
    if not isinstance(version_id, str) or not VERSION_ID_RE.fullmatch(version_id):
        raise RequestError("invalid version_id", 400)

    try:
        module = cache_builders(
            load_version_module(piece, version_id, versions_dir=versions_dir)
        )
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error

    shape = module.build()
    if not shape.is_valid or shape.volume <= 0:
        raise SystemExit("this version produces an invalid solid")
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

    exported = sorted(export_to(shape, out, f"{piece}-{version_id}"))
    downloads = [
        {"name": path.name, "path": path.name, "bytes": path.stat().st_size}
        for path in exported
    ]
    result = {
        "piece": piece,
        "version_id": version_id,
        "blocks": entries,
        "downloads": downloads,
    }
    # Written last: callers treat a directory with result.json as complete.
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--versions-dir", type=Path, default=VERSIONS_DIR)
    args = parser.parse_args()
    try:
        request = json.loads(sys.stdin.read(), parse_constant=lambda name: None)
        if not isinstance(request, dict):
            raise RequestError("request must be an object")
        preview_version(
            request.get("piece"),
            request.get("version_id"),
            args.out.resolve(),
            versions_dir=args.versions_dir.resolve(),
        )
    except RequestError as error:
        raise SystemExit(f"refused: {error}") from error


if __name__ == "__main__":
    main()
