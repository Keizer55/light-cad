"""Modelled values for the README's critical-measures table (read by common/spec.py).

Each key is the first cell of a README row; each value is a function that measures it on the
solid, so one probe that misses the material (parameters changed a lot) does not hide the rest.
Only what the solid can show is measured: the printed hole, the axle and the ring clearance
are not here.
"""

from common import measure

X = (1, 0, 0)
Z = (0, 0, 1)


def modelled(part, wheel):
    middle = part.WIDTH / 2
    bore_z = (part.BORE_TOP_Z + part.BORE_BOTTOM_Z) / 2
    return {
        "Axle hole, modelled": lambda: 2 * measure.spans(wheel, (0, 0, bore_z), X)[-1][0],
        "Groove bottom": lambda: 2 * measure.spans(wheel, (0, 0, middle), X)[-1][1],
        "Groove opening (between ridge flanks)": lambda: measure.gap(
            wheel, (part.GROOVE_LIP_R + 0.4, 0, middle), Z
        ),
        "Ridge": lambda: measure.size(wheel)[0],
        "Width": lambda: measure.size(wheel)[2],
    }
