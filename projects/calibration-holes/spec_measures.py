"""Modelled values for the README's critical-measures table (read by light_cad/spec.py)."""

from light_cad import measure

X = (1, 0, 0)
Y = (0, 1, 0)
Z = (0, 0, 1)


def modelled(part, plate):
    def vertical(i):
        hole = measure.hole_at(plate, (part.CENTRES[i], part.VERTICAL_Y, 0), Z)
        return hole.diameter_segment(X)

    def horizontal(i):
        point = (part.CENTRES[i], part.HORIZONTAL_Y, part.HORIZONTAL_Z)
        return measure.hole_at(plate, point, Y).diameter_segment(X)

    middle = (part.CENTRES[0] + part.CENTRES[1]) / 2
    return {
        "Smallest vertical hole": lambda: vertical(0),
        "Largest vertical hole": lambda: vertical(-1),
        "Smallest horizontal hole": lambda: horizontal(0),
        "Largest horizontal hole": lambda: horizontal(-1),
        "Plate thickness": lambda: measure.thickness_segment(
            plate, (middle, part.VERTICAL_Y, 1), Z
        ),
        "Wall thickness": lambda: measure.thickness_segment(
            plate, (middle, part.HORIZONTAL_Y, part.HORIZONTAL_Z), Y
        ),
        "Material between neighbouring holes": lambda: measure.thickness_segment(
            plate, (middle, part.VERTICAL_Y, part.BASE_THICKNESS / 2), X
        ),
    }
