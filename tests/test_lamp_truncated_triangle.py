"""Medidas críticas de projects/lamp-truncated-triangle/ (las del README de la pieza)."""

import importlib.util
import math
from pathlib import Path

import pytest

pytest.importorskip("build123d")

from build123d import Pos  # noqa: E402

from common import measure  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BED = 256.0  # mm, lado del volumen de impresión de la Bambu Lab A1
Y = (0, 1, 0)
Z = (0, 0, 1)


@pytest.fixture(scope="module")
def lamp():
    path = ROOT / "projects" / "lamp-truncated-triangle" / "part.py"
    spec = importlib.util.spec_from_file_location("lc_lamp_truncated_triangle", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def blocks(lamp):
    return lamp.blocks()


def test_each_block_is_one_valid_solid(blocks):
    for name, block in blocks.items():
        assert block.is_valid, name
        assert len(block.solids()) == 1, name


def test_assembled_height_is_the_sum_of_the_blocks(lamp):
    size = lamp.build().bounding_box().size
    expected = lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT + lamp.TOP_HEIGHT
    assert size.Z == pytest.approx(expected)


def test_bottom_block_is_as_tall_as_the_top_one(lamp):
    assert lamp.BOTTOM_HEIGHT == pytest.approx(50)
    assert lamp.TOP_HEIGHT == pytest.approx(50)


def test_plan_matches_the_truncated_triangle(lamp):
    size = lamp.build().bounding_box().size
    # Lados alternos largo y corte, ángulos de 120°.
    width = lamp.LONG_SIDE + lamp.CORNER_CUT
    depth = (lamp.LONG_SIDE + lamp.CORNER_CUT) * math.sin(math.radians(60))
    assert size.X == pytest.approx(width)
    assert size.Y == pytest.approx(depth)


def test_blocks_fit_the_printer_bed(blocks):
    for name, block in blocks.items():
        size = block.bounding_box().size
        assert max(size.X, size.Y, size.Z) <= BED, name


def test_plate_hole_matches_the_socket_thread(lamp, blocks):
    bottom = blocks["bottom"]
    z = lamp.PLATE_TOP - lamp.PLATE / 2
    hole = measure.hole_at(bottom, (0, 0, z), Z)
    assert hole.diameter == pytest.approx(lamp.hole_diameter(lamp.SOCKET_THREAD))
    assert hole.length == pytest.approx(lamp.PLATE)  # atraviesa la placa entera y nada más


def test_walls_plate_and_roof_have_their_thickness(lamp, blocks):
    """Pared, placa y techo miden lo que dice el README, medidos a través del material."""
    reach = lamp.face_normal_offset()
    # Cara larga del frente (en -Y), a un lado del corte del cable y por debajo de las ranuras.
    front_wall = (20, -reach + lamp.WALL / 2, 10)
    for name, block in blocks.items():
        assert measure.thickness(block, front_wall, Y) == pytest.approx(lamp.WALL), name
    plate = (20, 0, lamp.PLATE_TOP - lamp.PLATE / 2)
    assert measure.thickness(blocks["bottom"], plate, Z) == pytest.approx(lamp.PLATE)
    roof = (0, 0, lamp.TOP_HEIGHT - lamp.ROOF / 2)
    assert measure.thickness(blocks["top"], roof, Z) == pytest.approx(lamp.ROOF)


def test_cable_gate_runs_from_the_front_wall_to_the_plate_hole(lamp, blocks):
    """El corte llega de la pared al agujero por la placa: el cable entra de lado."""
    bottom = blocks["bottom"]
    reach = lamp.face_normal_offset()
    wall_mid = -reach + lamp.WALL / 2
    half = lamp.CABLE_SLOT_WIDTH / 2
    plate_mid = lamp.PLATE_TOP - lamp.PLATE / 2
    gate_top = lamp.PLATE_TOP + lamp.GATE_ABOVE_PLATE
    # Abierto en la pared del frente desde abajo hasta sobre la placa, y cerrado a los lados.
    for z in (1, lamp.CABLE_SLOT_HEIGHT + 2, plate_mid, gate_top - 1):
        assert not bottom.is_inside((0, wall_mid, z))
        assert bottom.is_inside((half + 1, wall_mid, z))
    # Por encima del corte la pared sigue entera.
    assert bottom.is_inside((0, wall_mid, gate_top + 2))
    # Sigue por la placa hasta el agujero, y la placa de detrás del agujero queda entera.
    assert not bottom.is_inside((0, -reach / 2, plate_mid))
    assert bottom.is_inside((half + 1, -reach / 2, plate_mid))
    assert bottom.is_inside((0, 8, plate_mid))


def test_top_slots_go_through_the_wall(lamp, blocks):
    top = blocks["top"]
    reach = lamp.face_normal_offset()
    wall_mid = -reach + lamp.WALL / 2
    z = lamp.SLOT_BOTTOM + lamp.SLOT_LENGTH / 2
    assert not top.is_inside((0, wall_mid, z))  # centro de la ranura central
    assert top.is_inside((lamp.SLOT_PITCH / 2, wall_mid, z))  # entre dos ranuras


def test_joints_do_not_touch_the_neighbour_block(lamp, blocks):
    """Los rebordes entran en el bloque vecino con holgura, sin solaparse con él."""
    middle = Pos(0, 0, lamp.BOTTOM_HEIGHT) * blocks["middle"]
    top = Pos(0, 0, lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT) * blocks["top"]
    assert (blocks["bottom"] & middle).volume == pytest.approx(0, abs=1e-6)
    assert (middle & top).volume == pytest.approx(0, abs=1e-6)


def test_joint_clearance_and_lip_thickness(lamp):
    """Entre la pared del bloque central y cada reborde queda CLEARANCE_PRESS, y el reborde
    mide LIP_WALL; medido de fuera a dentro a media altura del reborde, en la cara del frente."""
    assembled = lamp.build()
    reach = lamp.face_normal_offset()
    y_gap = -reach + lamp.WALL + lamp.CLEARANCE_PRESS / 2
    y_lip = -reach + lamp.WALL + lamp.CLEARANCE_PRESS + lamp.LIP_WALL / 2
    lower_joint = lamp.BOTTOM_HEIGHT + lamp.LIP_HEIGHT / 2
    upper_joint = lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT - lamp.LIP_HEIGHT / 2
    for z in (lower_joint, upper_joint):
        assert measure.gap(assembled, (0, y_gap, z), Y) == pytest.approx(lamp.CLEARANCE_PRESS)
        assert measure.thickness(assembled, (0, y_lip, z), Y) == pytest.approx(lamp.LIP_WALL)


def test_bulb_fits_inside_the_translucent_block(lamp):
    """La punta de la bombilla queda dentro del bloque central, con el aire previsto."""
    socket_mouth = lamp.PLATE_TOP + lamp.SOCKET_LENGTH
    bulb_tip = socket_mouth + lamp.BULB_OUT
    middle_top = lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT
    assert middle_top - bulb_tip == pytest.approx(lamp.AIR_ABOVE_BULB)
    assert middle_top - bulb_tip >= 10


def test_nut_fits_under_the_plate_and_clears_the_cable_slot(lamp):
    nut_bottom = lamp.PLATE_TOP - lamp.PLATE - lamp.NUT_LENGTH
    assert nut_bottom == pytest.approx(lamp.CABLE_DROP)
    assert nut_bottom >= lamp.CABLE_SLOT_HEIGHT


def test_bulb_has_air_around_it(lamp):
    """Entre el globo y la pared interior de una cara larga quedan al menos 15 mm."""
    # Diámetro del círculo inscrito en la planta.
    inscribed = (lamp.LONG_SIDE + 2 * lamp.CORNER_CUT) / math.sqrt(3)
    clear = inscribed - 2 * lamp.WALL
    assert (clear - lamp.BULB_DIAMETER) / 2 >= 15


def test_bottom_block_wraps_the_sunk_part_of_the_socket(lamp):
    """La carcasa llega hasta la boca del casquillo como mucho y le deja sitio alrededor."""
    socket_mouth = lamp.PLATE_TOP + lamp.SOCKET_LENGTH
    assert lamp.BOTTOM_HEIGHT == pytest.approx(lamp.PLATE_TOP + lamp.SOCKET_SINK)
    assert lamp.BOTTOM_HEIGHT <= socket_mouth
    # Diámetro del círculo inscrito en la planta, menos las dos paredes.
    clear = (lamp.LONG_SIDE + 2 * lamp.CORNER_CUT) / math.sqrt(3) - 2 * lamp.WALL
    assert (clear - lamp.SOCKET_DIAMETER) / 2 >= 10
