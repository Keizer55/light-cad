"""Modelled values for the README's critical-dimensions table (read by common/spec.py)."""

from common import measure

Y = (0, 1, 0)


def modelled(part, joint):
    lamp = part.lamp
    blocks = part.assembly()  # encajados, para que los extremos de la cota caigan sobre el visor
    plug, socket = blocks["plug"], blocks["socket"]
    reach = lamp.face_normal_offset()
    z_lip = part.PLUG_HEIGHT + lamp.LIP_HEIGHT / 2

    def socket_inner():
        return measure.gap_segment(socket, (0, 0, part.PLUG_HEIGHT + part.SOCKET_HEIGHT / 2), Y)

    def lip_outer():
        # The lip's inner width plus its two walls: the outer faces are the ends.
        return measure.gap_segment(plug, (0, 0, z_lip), Y).trimmed(
            start=-lamp.LIP_WALL, end=-lamp.LIP_WALL
        )

    wall = (0, -reach + lamp.WALL / 2, z_lip)
    lip = (0, -reach + lamp.WALL + lamp.CLEARANCE_PRESS + lamp.LIP_WALL / 2, z_lip)
    return {
        "Socket inner width, long face to opposite cut face": socket_inner,
        "Lip outer width, long face to opposite cut face": lip_outer,
        # Two separate measurements subtracted: no single pair of points, so no location.
        "Clearance per side = (socket inner − lip outer) / 2": lambda: (
            (socket_inner().length - lip_outer().length) / 2
        ),
        "Lip thickness": lambda: measure.thickness_segment(joint, lip, Y),
        "Lip protrusion above the plug": lambda: measure.extent(plug, "Z", at=lip).trimmed(
            start=part.PLUG_HEIGHT
        ),
        "Wall": lambda: measure.thickness_segment(joint, wall, Y),
        "Outer plan, long face to opposite cut face": lambda: measure.extent(socket, "Y"),
    }
