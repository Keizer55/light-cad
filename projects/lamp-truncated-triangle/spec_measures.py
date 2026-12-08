"""Modelled values for the README's critical-measures table (read by common/spec.py).

The bottom and top blocks carry a lip that nests into their neighbour, so the README's block
height is the block's height minus the lip. The heights are drawn along the wall of a long face,
away from the cable gate and the vent slots, so both ends of each height sit on material.
"""

from build123d import GeomType

from common import measure


def _horizontal_edge_at_y(shape, target_y: float):
    """Outer horizontal edge on the top face at y == target_y, ordered left to right."""
    top_z = shape.bounding_box().max.Z
    for edge in shape.edges().filter_by(GeomType.LINE):
        p0, p1 = edge @ 0, edge @ 1
        if (
            abs(p0.Z - top_z) < 1e-3
            and abs(p1.Z - top_z) < 1e-3
            and abs(p0.Y - target_y) < 1e-3
            and abs(p1.Y - target_y) < 1e-3
        ):
            start, end = (p0, p1) if p0.X <= p1.X else (p1, p0)
            return measure.Segment(start, end)
    raise ValueError(f"no horizontal edge found at y={target_y}")


def modelled(part, lamp):
    blocks = part.assembly()  # montados, para que los extremos de la cota caigan sobre el visor
    reach = part.face_normal_offset()
    wall = (0.4 * part.LONG_SIDE, -reach + part.WALL / 2, 0)
    z_mid = part.BOTTOM_HEIGHT + part.MIDDLE_HEIGHT / 2
    plate_z = part.PLATE_TOP - part.PLATE / 2
    back_y = blocks["middle"].bounding_box().max.Y
    return {
        # El reborde del inferior sobresale por arriba y el del superior por abajo.
        "Bottom block height": lambda: measure.extent(blocks["bottom"], "Z", at=wall).trimmed(
            end=part.LIP_HEIGHT
        ),
        "Middle block height": lambda: measure.extent(blocks["middle"], "Z", at=wall),
        "Top block height": lambda: measure.extent(blocks["top"], "Z", at=wall).trimmed(
            start=part.LIP_HEIGHT
        ),
        "Total height": lambda: measure.extent(lamp, "Z", at=wall),
        "Long side of the footprint (×3)": lambda: _horizontal_edge_at_y(
            blocks["middle"], -reach
        ),
        "Side of each corner cut (×3)": lambda: _horizontal_edge_at_y(
            blocks["middle"], back_y
        ),
        "Wall of the blocks": lambda: measure.thickness_segment(
            blocks["middle"], (0, -reach + part.WALL / 2, z_mid), (0, 1, 0)
        ),
        "Plate thickness": lambda: measure.thickness_segment(
            blocks["bottom"], (part.LONG_SIDE / 4, 0, plate_z), (0, 0, 1)
        ),
        "Socket thread, the one that goes through the plate": lambda: measure.hole_at(
            blocks["bottom"], (0, 0, plate_z), (0, 0, 1)
        ).diameter_segment((1, 0, 0)),
    }
