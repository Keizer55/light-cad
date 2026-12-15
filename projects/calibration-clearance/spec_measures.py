"""Modelled values for the README's critical-measures table (read by light_cad/spec.py)."""

from light_cad import measure

X = (1, 0, 0)
Z = (0, 0, 1)


def shaft(part, shape, i):
    return measure.thickness_segment(shape, (part.pin_x(i), part.PIN_Y, part.PIN_LENGTH / 2), X)


def socket(part, shape, i):
    return measure.hole_at(shape, (part.socket_x(i), part.SOCKET_Y, 0), Z).diameter


def clearance(part, shape, i):
    return (socket(part, shape, i) - shaft(part, shape, i).length) / 2


def modelled(part, shape):
    last = part.PAIR_COUNT - 1
    return {
        "Pin shaft diameter": lambda: shaft(part, shape, 0),  # a Segment: drawn on the model
        "Smallest clearance per side": lambda: clearance(part, shape, 0),
        "Largest clearance per side": lambda: clearance(part, shape, last),
        "Clearance step": lambda: clearance(part, shape, 1) - clearance(part, shape, 0),
        "Head diameter": lambda: measure.thickness_segment(
            shape, (part.pin_x(0), part.PIN_Y, part.HEAD_TOP - part.HEAD_THICKNESS / 2), X
        ),
        "Socket plate thickness": lambda: measure.thickness_segment(
            shape, (part.socket_x(0) + part.SOCKET_PITCH / 2, part.SOCKET_Y, 1), Z
        ),
        "Lead chamfer": lambda: part.LEAD_CHAMFER,
    }
