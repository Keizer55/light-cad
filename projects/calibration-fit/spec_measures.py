"""Modelled values for the README's critical-measures table (read by light_cad/spec.py)."""

from light_cad import measure


def pitch(plate):
    centres = sorted(hole.center.X for hole in measure.holes(plate, (0, 0, 1)))
    return (centres[-1] - centres[0]) / (len(centres) - 1)


def modelled(part, plate):
    return {
        # Between the first two holes, where there is material from face to face.
        "Thickness": lambda: measure.extent(
            plate, "Z", at=((part.hole_x(0) + part.hole_x(1)) / 2, 0, 0)
        ),
        "Hole pitch": lambda: pitch(plate),
    }
