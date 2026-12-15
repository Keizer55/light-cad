"""Objective geometry facts about each block of a piece *as it will be printed*.

The facts feed the slicer-settings proposal (brim, supports, walls...): bed contact, overhang
areas by angle, holes, tall-and-thin hints, and a sampled minimum wall. Everything is computed
from the block in print orientation (`light_cad.plate.print_blocks`), resting on z = 0, so the
numbers describe what the slicer will see. Nothing here is a slicer result: it is geometry.

Two honest limits. The overhang areas come from a tessellation (`STL_TOLERANCE`), so curved
surfaces are approximated by flat triangles. The minimum wall is *sampled* with rays on a grid;
a wall that falls between rays, or thinner than the grid spacing allows to see, can be missed.
"""

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from build123d import Shape

from light_cad.export import STL_ANGULAR_TOLERANCE, STL_TOLERANCE
from light_cad.measure import holes
from light_cad.parts import load_module
from light_cad.plate import BED_X, BED_Y, BED_Z, print_shapes
from light_cad.tolerances import LAYER_HEIGHT, MIN_WALL, NOZZLE_DIAMETER

# --- Geometry thresholds ---
# Overhang angle is measured from vertical: 0 deg = wall, 90 deg = flat ceiling.
OVERHANG_ANGLES = {"over_45": 45.0, "over_60": 60.0, "over_80": 80.0}  # deg, buckets (cumulative)
BED_Z_TOLERANCE = 1e-3  # mm, a face this close to z = 0 lies on the bed
BED_NORMAL_TOLERANCE = 1.0  # deg, how far a bed face normal may lean from -Z
HOLE_DEDUP = 0.01  # mm, holes closer in diameter than this are the same hole
GRAZING_SPAN = 0.05  # mm, sampled spans shorter than this are edge grazing, not walls
WALL_PARALLEL_COS = math.cos(math.radians(20))  # entry/exit normals this close to opposite: a wall
WALL_OBLIQUE_COS = math.cos(math.radians(45))  # |normal . ray| above this: ray not too oblique
WALL_NOISE = 0.01  # mm, a wall this close to a limit counts as meeting it (mesh and float noise)
SAMPLE_GRID = 15  # points per side of the sampling grid over the footprint
SAMPLE_HEIGHTS = (0.1, 0.5, 0.9)  # fraction of the height where X/Y rays are cast

# --- Warning thresholds ---
MIN_CONTACT_RATIO = 0.15  # bed contact / footprint below this: consider a brim
MAX_TIP_RATIO = 3.0  # height / smallest footprint side above this: may wobble
MIN_HOLE = 3.0  # mm, holes smaller than this print undersize
THIN_WALL_NOZZLES = 2  # a sampled wall under this many nozzle widths is a single pass
THIN_WALL = THIN_WALL_NOZZLES * NOZZLE_DIAMETER  # mm, 0.8


@dataclass
class BlockFacts:
    name: str
    size_mm: tuple[float, float, float]
    volume_mm3: float
    surface_mm2: float
    bed_contact_mm2: float
    first_layer_ratio: float  # bed contact / bounding-box footprint
    tip_ratio: float  # height / smallest footprint side
    overhang_mm2: dict[str, float]  # cumulative area beyond 45, 60 and 80 deg from vertical
    holes: list[dict]  # {axis, diameter_mm}, sorted
    smallest_hole_mm: float | None
    min_wall_sampled_mm: float | None  # sampled, not exhaustive
    below_min_wall: bool
    below_two_nozzles: bool
    warnings: list[str] = field(default_factory=list)


def tessellate(shape: Shape) -> np.ndarray:
    """The shape's mesh as an array (T, 3, 3) of triangle vertices (same mesh as the STL)."""
    vertices, triangles = shape.tessellate(STL_TOLERANCE, STL_ANGULAR_TOLERANCE)
    points = np.array([(v.X, v.Y, v.Z) for v in vertices], dtype=float)
    if not triangles:
        return np.zeros((0, 3, 3))
    return points[np.array(triangles)]


def _normals(tri: np.ndarray) -> np.ndarray:
    """Unnormalised triangle normals (length = twice the area)."""
    return np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])


def overhang_areas(tri: np.ndarray) -> dict[str, float]:
    """Area (mm²) of downward faces by overhang angle from vertical, bed layer excluded.

    Cumulative buckets: a face at 70 deg counts in `over_45` and `over_60`, not `over_80`.
    Triangles whose lowest vertex is within one layer of z = 0 are skipped: they print on or
    right above the bed.
    """
    normal = _normals(tri)
    length = np.linalg.norm(normal, axis=1)
    valid = (length > 0) & (normal[:, 2] < 0) & (tri[:, :, 2].min(axis=1) >= LAYER_HEIGHT)
    area = length[valid] / 2
    angle = np.degrees(np.arcsin(np.clip(-normal[valid, 2] / length[valid], 0, 1)))
    return {key: float(area[angle > limit].sum()) for key, limit in OVERHANG_ANGLES.items()}


def bed_contact(tri: np.ndarray) -> float:
    """Area (mm²) of downward-facing triangles lying on z = 0 (the first layer's footprint)."""
    normal = _normals(tri)
    length = np.linalg.norm(normal, axis=1)
    flat = (tri[:, :, 2].max(axis=1) <= BED_Z_TOLERANCE) & (length > 0)
    down = np.zeros(len(tri), dtype=bool)
    down[flat] = normal[flat, 2] / length[flat] < -math.cos(math.radians(BED_NORMAL_TOLERANCE))
    return float(length[down].sum() / 2)


def hole_list(shape: Shape) -> list[dict]:
    """Cylindrical holes with an axis along Z, X or Y, de-duplicated within HOLE_DEDUP."""
    found: list[dict] = []
    for axis, direction in (("Z", (0, 0, 1)), ("X", (1, 0, 0)), ("Y", (0, 1, 0))):
        diameters = sorted(hole.diameter for hole in holes(shape, direction))
        kept: list[float] = []
        for diameter in diameters:
            if not kept or diameter - kept[-1] > HOLE_DEDUP:
                kept.append(diameter)
        found += [{"axis": axis, "diameter_mm": round(d, 3)} for d in kept]
    return sorted(found, key=lambda h: (h["diameter_mm"], h["axis"]))


def _ray_spans(
    tri: np.ndarray, axis: int, origins: np.ndarray, chunk: int = 64
) -> list[list[tuple[float, float, np.ndarray, np.ndarray]]]:
    """Material spans of rays along +`axis` through the triangle mesh `tri` (T, 3, 3).

    `origins` are (R, 2) coordinates on the two other axes. Möller-Trumbore on the mesh, with
    the triangle normal telling entry from exit; duplicate hits on a shared edge are merged.
    Each span is (start, end, entry normal, exit normal), normals unit length.
    """
    u, v = [i for i in range(3) if i != axis]
    # Project to the plane perpendicular to the ray: barycentric test in 2D, depth along axis.
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    normal = np.cross(b - a, c - a)
    facing = normal[:, axis]  # < 0: ray enters the material through this triangle
    keep = np.abs(facing) > 1e-12
    a, b, c, facing = a[keep], b[keep], c[keep], facing[keep]
    unit = normal[keep] / np.linalg.norm(normal[keep], axis=1)[:, None]
    a2, b2, c2 = a[:, [u, v]], b[:, [u, v]], c[:, [u, v]]
    det = (b2[:, 0] - a2[:, 0]) * (c2[:, 1] - a2[:, 1]) - (c2[:, 0] - a2[:, 0]) * (
        b2[:, 1] - a2[:, 1]
    )
    result: list = []
    for start in range(0, len(origins), chunk):
        o = origins[start : start + chunk, None, :]  # (r, 1, 2)
        w1 = (
            (o[..., 0] - a2[:, 0]) * (c2[:, 1] - a2[:, 1])
            - (c2[:, 0] - a2[:, 0]) * (o[..., 1] - a2[:, 1])
        ) / det
        w2 = (
            (b2[:, 0] - a2[:, 0]) * (o[..., 1] - a2[:, 1])
            - (o[..., 0] - a2[:, 0]) * (b2[:, 1] - a2[:, 1])
        ) / det
        inside = (w1 >= 0) & (w2 >= 0) & (w1 + w2 < 1)
        depth = a[:, axis] + w1 * (b[:, axis] - a[:, axis]) + w2 * (c[:, axis] - a[:, axis])
        for row in range(inside.shape[0]):
            hit = inside[row]
            order = np.argsort(depth[row][hit])
            ts = depth[row][hit][order].tolist()
            enters = (facing[hit] < 0)[order].tolist()
            normals = unit[hit][order]
            merged: list[tuple[float, bool, np.ndarray]] = []
            for t, entering, n in zip(ts, enters, normals, strict=True):
                if merged and merged[-1][1] == entering and t - merged[-1][0] < 1e-6:
                    continue
                merged.append((t, entering, n))
            ray, opened = [], None
            for t, entering, n in merged:
                if entering and opened is None:
                    opened = (t, n)
                elif not entering and opened is not None:
                    ray.append((opened[0], t, opened[1], n))
                    opened = None
            result.append(ray)
    return result


def wall_thickness(span: tuple[float, float, np.ndarray, np.ndarray], axis: int) -> float | None:
    """The wall thickness a ray span stands for, or None if the span is not a wall.

    A span is a chord, not a thickness: a ray clipping a convex corner crosses a sliver much
    shorter than the wall. It counts as a wall only if its entry and exit faces are nearly
    antiparallel and the ray is not too oblique to them; the thickness is then the span
    projected on the face normal, which is exact for parallel faces.
    """
    start, end, n_in, n_out = span
    if float(np.dot(n_in, n_out)) > -WALL_PARALLEL_COS:
        return None
    along = abs(float(n_in[axis]))
    if along < WALL_OBLIQUE_COS:
        return None
    return (end - start) * along


def sampled_min_wall(shape: Shape, tri: np.ndarray) -> float | None:
    """Thinnest material span found by rays along X and Y at three heights, and along Z.

    Rays are cast on the tessellated mesh (the B-rep ray cast is far too slow on real pieces),
    on a SAMPLE_GRID x SAMPLE_GRID grid at cell centres. Sampled, not exhaustive: a wall
    narrower than a cell can slip between rays, and spans under GRAZING_SPAN are ignored as
    edge grazing. None if no ray found material.
    """
    box = shape.bounding_box()
    if tri.size == 0:
        return None
    low, high = (box.min.X, box.min.Y, box.min.Z), (box.max.X, box.max.Y, box.max.Z)

    def centres(i: int) -> np.ndarray:
        step = (high[i] - low[i]) / SAMPLE_GRID
        return low[i] + step * (np.arange(SAMPLE_GRID) + 0.5)

    def grid(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.array([(f, s) for f in first for s in second])

    spans_found: list[float] = []
    for fraction in SAMPLE_HEIGHTS:
        z = low[2] + (high[2] - low[2]) * fraction
        # X rays: origins on (y, z); Y rays: origins on (x, z); Z rays: origins on (x, y).
        for axis, other in ((0, 1), (1, 0)):
            origins = grid(centres(other), np.array([z]))
            for ray in _ray_spans(tri, axis, origins):
                spans_found += [wall_thickness(span, axis) for span in ray]
    for ray in _ray_spans(tri, 2, grid(centres(0), centres(1))):
        spans_found += [wall_thickness(span, 2) for span in ray]
    real = [span for span in spans_found if span is not None and span >= GRAZING_SPAN]
    return min(real) if real else None


def block_facts(name: str, shape: Shape) -> BlockFacts:
    """All facts of one block; `shape` must be in print orientation (resting on z = 0)."""
    box = shape.bounding_box()
    x, y, z = box.size.X, box.size.Y, box.size.Z
    footprint = x * y
    tri = tessellate(shape)
    contact = bed_contact(tri)
    overhang = {k: round(v, 3) for k, v in overhang_areas(tri).items()}
    hole_facts = hole_list(shape)
    smallest = min((h["diameter_mm"] for h in hole_facts), default=None)
    wall = sampled_min_wall(shape, tri)
    short_side = min(x, y)
    facts = BlockFacts(
        name=name,
        size_mm=(round(x, 3), round(y, 3), round(z, 3)),
        volume_mm3=round(shape.volume, 3),
        surface_mm2=round(sum(face.area for face in shape.faces()), 3),
        bed_contact_mm2=round(contact, 3),
        first_layer_ratio=round(contact / footprint, 4) if footprint else 0.0,
        tip_ratio=round(z / short_side, 3) if short_side else 0.0,
        overhang_mm2=overhang,
        holes=hole_facts,
        smallest_hole_mm=smallest,
        min_wall_sampled_mm=round(wall, 3) if wall is not None else None,
        below_min_wall=wall is not None and wall < MIN_WALL - WALL_NOISE,
        below_two_nozzles=wall is not None and wall < THIN_WALL - WALL_NOISE,
    )
    facts.warnings = _warnings(facts)
    return facts


def _warnings(f: BlockFacts) -> list[str]:
    x, y, z = f.size_mm
    out = []
    if z > BED_Z or x > BED_X or y > BED_Y:
        out.append(
            f"does not fit the bed ({x:g} × {y:g} × {z:g} mm vs {BED_X:g} × {BED_Y:g} × {BED_Z:g})"
        )
    if f.first_layer_ratio < MIN_CONTACT_RATIO:
        out.append(
            f"small bed contact ({f.first_layer_ratio:.0%} of the footprint): consider a brim"
        )
    if f.overhang_mm2["over_60"] > 0:
        out.append(f"overhangs past 60°: {f.overhang_mm2['over_60']:.0f} mm²; supports or reorient")
    if f.overhang_mm2["over_80"] > 0:
        out.append(
            f"near-horizontal ceilings/bridges: {f.overhang_mm2['over_80']:.0f} mm²; check bridging"
        )
    if f.tip_ratio > MAX_TIP_RATIO:
        out.append(
            f"tall and thin (height/footprint {f.tip_ratio:.1f}): may wobble, consider a brim"
        )
    if f.smallest_hole_mm is not None and f.smallest_hole_mm < MIN_HOLE:
        out.append(
            f"small holes (Ø{f.smallest_hole_mm:g} mm) print undersize: check hole compensation"
        )
    if f.below_min_wall:
        out.append(f"sampled wall {f.min_wall_sampled_mm:g} mm is below MIN_WALL ({MIN_WALL:g} mm)")
    if f.below_two_nozzles:
        out.append(
            f"sampled wall under {THIN_WALL:g} mm: single-pass wall, may need thin-wall options"
        )
    return out


def piece_facts(piece: str, *, projects_dir: Path | None = None) -> dict:
    """Facts of every block of `piece`; `material` is None for the caller to fill in."""
    module = load_module(piece, projects_dir=projects_dir)
    return {
        "piece": piece,
        "material": None,
        "blocks": [asdict(block_facts(n, s)) for n, s in print_shapes(module, piece).items()],
        "bed": {"x_mm": BED_X, "y_mm": BED_Y, "z_mm": BED_Z},
    }


def to_markdown(facts: dict) -> str:
    """A compact table plus the warnings, ready to paste into chat or a README."""
    lines = [
        f"Print facts: {facts['piece']}" + (f" ({facts['material']})" if facts["material"] else ""),
        "",
        "| Block | Size (mm) | Volume (cm³) | Bed contact (mm²) | Tip | >45° / >60° / >80° (mm²) "
        "| Holes (Ø mm) | Min wall (mm, sampled) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for b in facts["blocks"]:
        o = b["overhang_mm2"]
        holes_text = ", ".join(f"{h['diameter_mm']:g}{h['axis']}" for h in b["holes"]) or "none"
        wall = "n/a" if b["min_wall_sampled_mm"] is None else f"{b['min_wall_sampled_mm']:g}"
        x, y, z = b["size_mm"]
        lines.append(
            f"| {b['name']} | {x:g} × {y:g} × {z:g} | {b['volume_mm3'] / 1000:.2f} "
            f"| {b['bed_contact_mm2']:.0f} ({b['first_layer_ratio']:.0%}) | {b['tip_ratio']:.2f} "
            f"| {o['over_45']:.0f} / {o['over_60']:.0f} / {o['over_80']:.0f} "
            f"| {holes_text} | {wall} |"
        )
    lines += ["", "Warnings:"]
    warned = [(b["name"], w) for b in facts["blocks"] for w in b["warnings"]]
    lines += [f"- {name}: {w}" for name, w in warned] or ["- none"]
    return "\n".join(lines)
