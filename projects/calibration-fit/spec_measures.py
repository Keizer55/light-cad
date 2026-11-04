"""Modelled values for the README's critical-measures table (read by common/spec.py)."""

from common import measure


def pitch(plate):
    centres = sorted(hole.center.X for hole in measure.holes(plate, (0, 0, 1)))
    return (centres[-1] - centres[0]) / (len(centres) - 1)


def modelled(part, plate):
    return {
        "Thickness": lambda: measure.size(plate)[2],
        "Hole pitch": lambda: pitch(plate),
    }
