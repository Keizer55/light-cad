"""Modelled values for the README's critical-measures table (read by light_cad/spec.py).

The middle tube is inset from the footprint and goes inside both neighbours, so its height is
its whole printed length. The heights are drawn along the wall of a long face, away from the
cable notch and the vent slots, so both ends of each height sit on material.
"""

from build123d import GeomType

from light_cad import measure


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
    tube_y = -reach + part.tube_inset() + part.MIDDLE_WALL / 2
    tube = (wall[0], tube_y, 0)
    plate_z = part.PLATE_TOP - part.PLATE / 2
    back_y = blocks["top"].bounding_box().max.Y
    return {
        "Bottom block height": lambda: measure.extent(blocks["bottom"], "Z", at=wall),
        "Middle block height": lambda: measure.extent(blocks["middle"], "Z", at=tube),
        "Top block height": lambda: measure.extent(blocks["top"], "Z", at=wall),
        "Total height": lambda: measure.extent(lamp, "Z", at=wall),
        "Long side of the footprint (×3)": lambda: _horizontal_edge_at_y(
            blocks["top"], -reach
        ),
        "Side of each corner cut (×3)": lambda: _horizontal_edge_at_y(
            blocks["top"], back_y
        ),
        "Wall of the opaque blocks": lambda: measure.thickness_segment(
            blocks["bottom"], (wall[0], wall[1], part.BOTTOM_HEIGHT / 2), (0, 1, 0)
        ),
        "Wall of the middle tube (translucent)": lambda: measure.thickness_segment(
            blocks["middle"], (0, tube_y, z_mid), (0, 1, 0)
        ),
        "Plate thickness": lambda: measure.thickness_segment(
            blocks["plate"], (part.LONG_SIDE / 4, 0, plate_z), (0, 0, 1)
        ),
        "Socket thread, the one that goes through the plate": lambda: measure.hole_at(
            blocks["plate"], (0, 0, plate_z), (0, 0, 1)
        ).diameter_segment((1, 0, 0)),
    }
