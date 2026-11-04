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
    # Where there is material from face to face: between the front pocket and the groove lip.
    web_x = (part.FRONT_POCKET_DIAMETER / 2 + part.GROOVE_LIP_R) / 2

    def widest():
        """The z where the wheel is widest, so the ends of "Ridge" sit on the surface."""
        zs = [part.WIDTH * i / 62 for i in range(63)]
        return max(zs, key=lambda z: measure.outline(wheel, (0, 0, z), X).length)
    return {
        # The wheel is round about Z: the bore and the groove bottom are both diameters through
        # the axis, measured from the first to the last material point of the line along X.
        "Axle hole, modelled": lambda: measure.gap_segment(wheel, (0, 0, bore_z), X),
        "Groove bottom": lambda: measure.outline(wheel, (0, 0, middle), X),
        "Groove opening (between ridge flanks)": lambda: measure.gap_segment(
            wheel, (part.GROOVE_LIP_R + 0.4, 0, middle), Z
        ),
        "Ridge": lambda: measure.extent(wheel, "X", at=(0, 0, widest())),
        "Width": lambda: measure.extent(wheel, "Z", at=(web_x, 0, 0)),
    }
