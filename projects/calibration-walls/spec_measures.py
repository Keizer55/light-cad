"""Modelled values for the README's critical-measures table (read by light_cad/spec.py)."""

from light_cad import measure

X = (1, 0, 0)
Z = (0, 0, 1)


def wall(part, shape, i):
    point = (part.column_x(i), part.WALL_Y, part.BASE_THICKNESS + part.WALL_HEIGHT / 2)
    return measure.thickness_segment(shape, point, X)


def rib(part, shape, i):
    point = (part.column_x(i), part.RIB_Y, part.BASE_THICKNESS + part.RIB_HEIGHT / 2)
    return measure.thickness_segment(shape, point, X)


def modelled(part, shape):
    last = part.COUNT - 1
    return {
        "Thinnest wall": lambda: wall(part, shape, 0),
        "Thickest wall": lambda: wall(part, shape, last),
        "Thinnest rib": lambda: rib(part, shape, 0),
        "Thickest rib": lambda: rib(part, shape, last),
        "Base thickness": lambda: measure.thickness_segment(
            shape, (part.EDGE_MARGIN / 2, part.EDGE_MARGIN / 2, part.BASE_THICKNESS / 2), Z
        ),
        # Base and wall are one solid: the segment runs from the bed, the height starts at the base.
        "Wall height above the base": lambda: measure.thickness_segment(
            shape, (part.column_x(0), part.WALL_Y, part.BASE_THICKNESS + 1), Z
        ).trimmed(start=part.BASE_THICKNESS),
        "Rib height above the base": lambda: measure.thickness_segment(
            shape, (part.column_x(0), part.RIB_Y, part.BASE_THICKNESS / 2), Z
        ).trimmed(start=part.BASE_THICKNESS),
    }
