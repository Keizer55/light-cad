"""A structured inspection report for a built part: did it work, how big, what is wrong.

This is the feedback loop a caller that cannot see the model needs after every build (an MCP
agent, the server, a script): validity, solids, volume, bounding box, holes, sampled wall and
print warnings as one plain dict. Everything in the report is JSON-serialisable (dicts, lists,
strings, numbers, booleans, None), with units in the key names (`_mm`, `_mm2`, `_mm3`), floats
rounded to 3 decimals (ratios to 4, as in `light_cad.printfacts`), and keys in a fixed order.

The module is called `report`, not `inspect`, so it never shadows the standard library module
inside the package; the public function is `inspect_part`.
"""

from pathlib import Path

from build123d import Pos, Shape

from light_cad.identity import build_identity
from light_cad.parts import Assembly, load_module, validate_request
from light_cad.plate import print_shapes
from light_cad.printfacts import block_facts, hole_list


def inspect_part(
    target: Shape | Assembly | dict[str, Shape] | str,
    params: dict | None = None,
    *,
    projects_dir: Path | None = None,
    print_facts: bool = True,
    expect_single_solid: bool = False,
) -> dict:
    """Inspect a part and return the report dict described below. Nothing is printed.

    `target` is one of:

    - a build123d shape: reported as a single block called "part", bounding box as modelled;
    - an `Assembly` or a `{name: shape}` dict: one block per entry, in the given order;
    - a piece id (str): built through the usual paths, honouring `blocks()` and
      `PRINT_ROTATIONS`, so its blocks are reported in print orientation resting on z = 0.
      `params` ({parameter: number}) is checked with `validate_request` first and applied as
      overrides; the report's `params` holds the values actually applied (defaults dropped).

    Print facts (bed contact, overhangs, sampled minimum wall, and their warnings) come from
    `light_cad.printfacts.block_facts` on each block translated to rest on z = 0, so for a
    shape or assembly the modelled orientation is assumed to be the print orientation. Pass
    `print_facts=False` for a faster geometry-only report (the print fields are then None);
    holes are reported either way. `expect_single_solid=True` adds a warning for a block made
    of several separate solids (off by default: coupons and sets do that on purpose).

    `ok` is the validation verdict: every block is a valid shape with at least one solid and
    positive volume. Warnings (thin wall, overhangs, small holes...) do not change `ok`; they
    are listed per block and aggregated, prefixed with the block name, at the top level.
    `errors` holds the reasons `ok` is False, also prefixed.

    Bad requests raise instead of returning a report: `RequestError` (with its HTTP `status`)
    for an unknown piece or parameter value, `ValueError` for `params` without a piece id,
    `TypeError` for an unsupported `target`, and whatever a part script itself raises while
    building. A built shape that is invalid or empty is reported, not raised.

    Example (a 20 × 10 × 5 mm box with a Ø4 hole, abbreviated)::

        {
          "ok": true,
          "piece": null,
          "params": {},
          "blocks": [{
            "name": "part", "ok": true, "is_valid": true, "solid_count": 1,
            "volume_mm3": 937.168, "surface_mm2": 737.699,
            "bbox_mm": {"min": [-10.0, -5.0, -2.5], "max": [10.0, 5.0, 2.5],
                        "size": [20.0, 10.0, 5.0], "centre": [0.0, 0.0, 0.0]},
            "holes": [{"axis": "Z", "diameter_mm": 4.0}], "smallest_hole_mm": 4.0,
            "min_wall_sampled_mm": 3.001, "overhang_mm2": {"over_45": 0.0, ...},
            "bed_contact_mm2": 187.439, "first_layer_ratio": 0.9372, "tip_ratio": 0.5,
            "warnings": [], "errors": []
          }],
          "totals": {"block_count": 1, "solid_count": 1, "volume_mm3": 937.168,
                     "surface_mm2": 737.699, "bbox_mm": {...}},
          "warnings": [], "errors": []
        }
    """
    piece, applied, blocks = _resolve(target, params, projects_dir)
    # Additive: the build identity (cache key) when the target was a piece id,
    # so a caller can store the report under the fingerprint it belongs to.
    identity = (
        build_identity(piece, applied, projects_dir=projects_dir) if piece is not None else None
    )
    reports = [
        _inspect_block(
            name, shape, print_facts=print_facts, expect_single_solid=expect_single_solid
        )
        for name, shape in blocks.items()
    ]
    errors = [f"{b['name']}: {e}" for b in reports for e in b["errors"]]
    if not reports:
        errors.append("no blocks to inspect")
    return {
        "ok": bool(reports) and all(b["ok"] for b in reports),
        "piece": piece,
        "params": applied,
        "identity": identity,
        "blocks": reports,
        "totals": _totals(reports),
        "warnings": [f"{b['name']}: {w}" for b in reports for w in b["warnings"]],
        "errors": errors,
    }


def _resolve(
    target: Shape | Assembly | dict[str, Shape] | str,
    params: dict | None,
    projects_dir: Path | None,
) -> tuple[str | None, dict, dict[str, Shape]]:
    """(piece id, applied params, blocks) for any accepted `target`."""
    if isinstance(target, str):
        piece, applied = validate_request(target, params or {}, projects_dir=projects_dir)
        module = load_module(piece, overrides=applied or None, projects_dir=projects_dir)
        return piece, applied, print_shapes(module, piece)
    if params:
        raise ValueError("params only apply when target is a piece id")
    if isinstance(target, Assembly):
        return None, {}, dict(target.shapes)
    if isinstance(target, dict):
        return None, {}, dict(target)
    if isinstance(target, Shape):
        return None, {}, {"part": target}
    raise TypeError(
        "target must be a shape, an Assembly, a {name: shape} dict or a piece id, "
        f"not {type(target).__name__}"
    )


def _inspect_block(
    name: str, shape: Shape, *, print_facts: bool, expect_single_solid: bool
) -> dict:
    if not isinstance(shape, Shape):
        raise TypeError(f"block {name!r} is not a shape: {type(shape).__name__}")
    solids = shape.solids()
    volume = float(shape.volume)
    errors = []
    if not shape.is_valid:
        errors.append("shape is not valid (OCCT check failed)")
    if not solids:
        errors.append("no solids")
    if volume <= 0:
        errors.append(f"volume is not positive ({volume:g} mm³)")

    warnings = []
    if expect_single_solid and len(solids) > 1:
        warnings.append(f"{len(solids)} separate solids in one block, expected a single solid")

    facts = None
    holes: list[dict] = []
    if not errors:
        holes = hole_list(shape)
        if print_facts:
            try:
                facts = block_facts(name, _on_bed(shape))
            except Exception as error:  # tessellation/sampling can fail on odd geometry
                warnings.append(f"print facts unavailable: {type(error).__name__}: {error}")
    if facts is not None:
        holes = facts.holes
        warnings += facts.warnings

    box = shape.bounding_box()
    return {
        "name": name,
        "ok": not errors,
        "is_valid": bool(shape.is_valid),
        "solid_count": len(solids),
        "volume_mm3": _round(volume),
        "surface_mm2": _round(sum(face.area for face in shape.faces())),
        "bbox_mm": {
            "min": _vector(box.min),
            "max": _vector(box.max),
            "size": _vector(box.size),
            "centre": _vector(box.center()),
        },
        "holes": holes,
        "smallest_hole_mm": min((h["diameter_mm"] for h in holes), default=None),
        "min_wall_sampled_mm": facts.min_wall_sampled_mm if facts else None,
        "overhang_mm2": facts.overhang_mm2 if facts else None,
        "bed_contact_mm2": facts.bed_contact_mm2 if facts else None,
        "first_layer_ratio": facts.first_layer_ratio if facts else None,
        "tip_ratio": facts.tip_ratio if facts else None,
        "warnings": warnings,
        "errors": errors,
    }


def _totals(reports: list[dict]) -> dict:
    """Block/solid counts, summed volume and surface, and the union bounding box."""
    bbox = None
    if reports:
        low = [min(b["bbox_mm"]["min"][i] for b in reports) for i in range(3)]
        high = [max(b["bbox_mm"]["max"][i] for b in reports) for i in range(3)]
        bbox = {
            "min": low,
            "max": high,
            "size": [_round(high[i] - low[i]) for i in range(3)],
            "centre": [_round((low[i] + high[i]) / 2) for i in range(3)],
        }
    return {
        "block_count": len(reports),
        "solid_count": sum(b["solid_count"] for b in reports),
        "volume_mm3": _round(sum(b["volume_mm3"] for b in reports)),
        "surface_mm2": _round(sum(b["surface_mm2"] for b in reports)),
        "bbox_mm": bbox,
    }


def _on_bed(shape: Shape) -> Shape:
    """`shape` translated so its bounding box rests on z = 0 (print orientation assumed)."""
    box = shape.bounding_box()
    if max(abs(box.min.X), abs(box.min.Y), abs(box.min.Z)) <= 1e-12:
        return shape
    return Pos(-box.min.X, -box.min.Y, -box.min.Z) * shape


def _round(value: float, digits: int = 3) -> float:
    rounded = round(float(value), digits)
    return rounded + 0.0  # -0.0 becomes 0.0


def _vector(vector) -> list[float]:
    return [_round(vector.X), _round(vector.Y), _round(vector.Z)]
