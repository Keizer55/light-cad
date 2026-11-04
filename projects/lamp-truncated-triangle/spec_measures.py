"""Modelled values for the README's critical-measures table (read by common/spec.py).

The bottom and top blocks carry a lip that nests into their neighbour, so the README's block
height is the block's height minus the lip. The heights are drawn along the wall of a long face,
away from the cable gate and the vent slots, so both ends of each height sit on material.
"""

from common import measure


def modelled(part, lamp):
    blocks = part.assembly()  # montados, para que los extremos de la cota caigan sobre el visor
    wall = (0.4 * part.LONG_SIDE, -part.face_normal_offset() + part.WALL / 2, 0)
    return {
        # El reborde del inferior sobresale por arriba y el del superior por abajo.
        "Altura bloque inferior": lambda: measure.extent(blocks["bottom"], "Z", at=wall).trimmed(
            end=part.LIP_HEIGHT
        ),
        "Altura bloque central": lambda: measure.extent(blocks["middle"], "Z", at=wall),
        "Altura bloque superior": lambda: measure.extent(blocks["top"], "Z", at=wall).trimmed(
            start=part.LIP_HEIGHT
        ),
        "Altura total": lambda: measure.extent(lamp, "Z", at=wall),
    }
