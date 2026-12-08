"""Modelled values for the README's critical-dimensions table (read by common/spec.py)."""

from common import measure

Y = (0, 1, 0)


def modelled(part, joint):
    lamp = part.lamp
    blocks = part.assembly()  # encajados, para que los extremos de la cota caigan sobre el visor
    plug, socket = blocks["plug"], blocks["socket"]
    reach = lamp.face_normal_offset()
    seat = part.SOCKET_HEIGHT - lamp.JOINT_DEPTH
    z_joint = seat + lamp.JOINT_DEPTH / 2

    def socket_inner():
        return measure.gap_segment(socket, (0, 0, z_joint), Y)

    def tube_outer():
        # The tube's inner width plus its two walls: the outer faces are the ends.
        return measure.gap_segment(plug, (0, 0, z_joint), Y).trimmed(
            start=-lamp.WALL, end=-lamp.WALL
        )

    skirt = (0, -reach + lamp.SKIRT / 2, z_joint)
    tube = (0, -reach + lamp.tube_inset() + lamp.WALL / 2, z_joint)
    return {
        "Socket inner width, long face to opposite cut face": socket_inner,
        "Tube outer width, long face to opposite cut face": tube_outer,
        # Two separate measurements subtracted: no single pair of points, so no location.
        "Clearance per side = (socket inner − tube outer) / 2": lambda: (
            (socket_inner().length - tube_outer().length) / 2
        ),
        "Skirt thickness": lambda: measure.thickness_segment(joint, skirt, Y),
        "Joint depth": lambda: measure.extent(socket, "Z", at=skirt).trimmed(start=seat),
        "Tube wall": lambda: measure.thickness_segment(joint, tube, Y),
        "Outer plan, long face to opposite cut face": lambda: measure.extent(socket, "Y"),
    }
