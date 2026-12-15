"""Print plates for the Bambu Lab A1: blocks laid out on the bed and written as 3MF.

A plate is what goes into Bambu Studio as one print job. Each block of each piece is placed in
its print orientation (the piece's `blocks()` if it has one, else its `build()`; then the
optional `PRINT_ROTATIONS`), resting on z = 0, and packed in rows on the bed. What does not fit
goes on the next plate: one 3MF per plate, because several plates in one file is Bambu
Studio's own project format, not plain 3MF.
"""

from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from build123d import Mesher, Pos, Rot, Shape

from light_cad.export import STL_ANGULAR_TOLERANCE, STL_TOLERANCE, bake_location

# The bed, from docs/printer.md (Bambu Lab A1, 256 × 256 × 256 mm). Coordinates as in Bambu
# Studio: origin at the front-left corner of the plate, X to the right, Y to the back.
BED_X = 256.0  # mm, bed width
BED_Y = 256.0  # mm, bed depth
BED_Z = 256.0  # mm, maximum print height
PLATE_MARGIN = 10.0  # mm, kept clear around the edge of the bed (purge line, clips)
PLATE_GAP = 8.0  # mm, between two blocks on the same plate


@dataclass
class Placed:
    """A block on a plate: its name in the 3MF and its solid already in plate coordinates."""

    name: str
    shape: Shape


def print_shapes(module: ModuleType, piece: str) -> dict[str, Shape]:
    """The blocks of a loaded piece in print orientation, each resting on z = 0.

    `blocks()` gives the blocks as printed; a piece without it prints its `build()` as one
    block. `PRINT_ROTATIONS = {"block": (x, y, z)}` (degrees) turns a block before it is laid
    down, when its README prints it in another orientation than the modelled one.

    The location is not baked into the geometry (see `print_blocks`): baking turns cylinders
    into B-splines, and `measure.holes` finds no holes in a baked shape.
    """
    blocks = module.blocks() if hasattr(module, "blocks") else {piece: module.build()}
    rotations = getattr(module, "PRINT_ROTATIONS", {})
    unknown = sorted(set(rotations) - set(blocks))
    if unknown:
        raise ValueError(f"{piece}: PRINT_ROTATIONS names unknown blocks: {', '.join(unknown)}")
    named = {}
    for key, shape in blocks.items():
        if key in rotations:
            shape = Rot(*rotations[key]) * shape
        box = shape.bounding_box()
        name = key if key == piece else f"{piece}-{key}"
        named[name] = Pos(-box.min.X, -box.min.Y, -box.min.Z) * shape
    return named


def print_blocks(module: ModuleType, piece: str) -> dict[str, Shape]:
    """`print_shapes` with the location baked into the geometry, ready to pack and export."""
    return {
        name: _on_bed(bake_location(shape)) for name, shape in print_shapes(module, piece).items()
    }


def _on_bed(shape: Shape) -> Shape:
    """`shape` moved so its bounding box starts at the origin (resting on z = 0)."""
    box = shape.bounding_box()
    if max(abs(box.min.X), abs(box.min.Y), abs(box.min.Z)) <= 1e-12:
        return shape
    return bake_location(Pos(-box.min.X, -box.min.Y, -box.min.Z) * shape)


def layout(blocks: dict[str, Shape]) -> list[list[Placed]]:
    """Pack `blocks` (each resting at the origin) onto as few plates as needed.

    Rows from the front of the bed, tallest footprint first; each plate is then centred on the
    bed. Raises ValueError for a block that does not fit an empty plate.
    """
    usable_x = BED_X - 2 * PLATE_MARGIN
    usable_y = BED_Y - 2 * PLATE_MARGIN
    sizes = {name: shape.bounding_box().size for name, shape in blocks.items()}
    for name, size in sizes.items():
        if size.X > usable_x or size.Y > usable_y or size.Z > BED_Z:
            raise ValueError(
                f"{name} ({size.X:.0f} × {size.Y:.0f} × {size.Z:.0f} mm) does not fit the bed "
                f"({usable_x:.0f} × {usable_y:.0f} usable, {BED_Z:.0f} high)"
            )

    order = sorted(blocks, key=lambda name: -sizes[name].Y)
    plates: list[list[tuple[str, float, float]]] = [[]]
    x = y = row_depth = 0.0
    for name in order:
        size = sizes[name]
        if x and x + size.X > usable_x:  # next row
            x, y, row_depth = 0.0, y + row_depth + PLATE_GAP, 0.0
        if y + size.Y > usable_y:  # next plate
            plates.append([])
            x = y = row_depth = 0.0
        plates[-1].append((name, x, y))
        x += size.X + PLATE_GAP
        row_depth = max(row_depth, size.Y)

    result = []
    for plate in plates:
        width = max(px + sizes[name].X for name, px, _ in plate)
        depth = max(py + sizes[name].Y for name, _, py in plate)
        dx, dy = (BED_X - width) / 2, (BED_Y - depth) / 2
        result.append(
            [
                Placed(name, bake_location(Pos(px + dx, py + dy, 0) * blocks[name]))
                for name, px, py in plate
            ]
        )
    return result


def write_3mf(plate: list[Placed], path: Path) -> Path:
    """Write one plate as a 3MF (millimetres), one named object per block.

    The mesh is as fine as the STL (decision 2026-10-23), so slicing the 3MF or the STL gives
    the same part.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    mesher = Mesher()
    for item in plate:
        shape = item.shape
        shape.label = item.name
        mesher.add_shape(
            shape,
            linear_deflection=STL_TOLERANCE,
            angular_deflection=STL_ANGULAR_TOLERANCE,
            part_number=item.name,
        )
    mesher.write(str(path))
    return path


def plate_files(blocks: dict[str, Shape], folder: Path, name: str) -> list[Path]:
    """Lay out `blocks` and write one 3MF per plate: <name>.3mf, or <name>-plate<N>.3mf."""
    plates = layout(blocks)
    if len(plates) == 1:
        return [write_3mf(plates[0], folder / f"{name}.3mf")]
    return [
        write_3mf(plate, folder / f"{name}-plate{index}.3mf")
        for index, plate in enumerate(plates, start=1)
    ]
