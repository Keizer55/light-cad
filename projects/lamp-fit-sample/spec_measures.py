"""Modelled values for the README's critical-dimensions table (read by common/spec.py)."""

from common import measure

Y = (0, 1, 0)


def modelled(part, joint):
    lamp = part.lamp
    blocks = part.blocks()
    plug, socket = blocks["plug"], blocks["socket"]
    reach = lamp.face_normal_offset()
    z_lip = part.PLUG_HEIGHT + lamp.LIP_HEIGHT / 2

    def socket_inner():
        return measure.gap(socket, (0, 0, part.SOCKET_HEIGHT / 2), Y)

    def lip_outer():
        return measure.gap(plug, (0, 0, z_lip), Y) + 2 * lamp.LIP_WALL

    wall = (0, -reach + lamp.WALL / 2, z_lip)
    lip = (0, -reach + lamp.WALL + lamp.CLEARANCE_PRESS + lamp.LIP_WALL / 2, z_lip)
    return {
        "Socket inner width, long face to opposite cut face": socket_inner,
        "Lip outer width, long face to opposite cut face": lip_outer,
        "Clearance per side = (socket inner − lip outer) / 2": lambda: (
            (socket_inner() - lip_outer()) / 2
        ),
        "Lip thickness": lambda: measure.thickness(joint, lip, Y),
        "Lip protrusion above the plug": lambda: measure.size(plug)[2] - part.PLUG_HEIGHT,
        "Wall": lambda: measure.thickness(joint, wall, Y),
        "Outer plan, long face to opposite cut face": lambda: measure.size(socket)[1],
    }
