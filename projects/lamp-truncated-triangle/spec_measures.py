"""Modelled values for the README's critical-measures table (read by common/spec.py).

The bottom and top blocks carry a lip that nests into their neighbour, so the README's block
height is the block's height minus the lip.
"""

from common import measure


def modelled(part, lamp):
    blocks = part.blocks()
    return {
        "Altura bloque inferior": lambda: measure.size(blocks["bottom"])[2] - part.LIP_HEIGHT,
        "Altura bloque central": lambda: measure.size(blocks["middle"])[2],
        "Altura bloque superior": lambda: measure.size(blocks["top"])[2] - part.LIP_HEIGHT,
        "Altura total": lambda: measure.size(lamp)[2],
    }
