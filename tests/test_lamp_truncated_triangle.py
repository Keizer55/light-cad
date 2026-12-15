"""Medidas críticas de projects/lamp-truncated-triangle/ (las del README de la pieza)."""

import importlib.util
import math
from pathlib import Path

import pytest

pytest.importorskip("build123d")

from build123d import Pos  # noqa: E402

from light_cad import measure  # noqa: E402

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
    hole = measure.hole_at(blocks["plate"], (0, 0, lamp.PLATE / 2), Z)
    assert hole.diameter == pytest.approx(lamp.hole_diameter(lamp.SOCKET_THREAD))
    assert hole.length == pytest.approx(lamp.PLATE)  # atraviesa la placa entera y nada más


def test_walls_plate_and_roof_have_their_thickness(lamp, blocks):
    """Pared, placa y techo miden lo que dice el README, medidos a través del material."""
    reach = lamp.face_normal_offset()
    # Cara larga del frente (en -Y), a un lado del corte del cable y por debajo de las ranuras.
    front_wall = (20, -reach + lamp.WALL / 2, 10)
    assert measure.thickness(blocks["bottom"], front_wall, Y) == pytest.approx(lamp.WALL)
    assert measure.thickness(blocks["top"], (20, front_wall[1], 20), Y) == pytest.approx(lamp.WALL)
    tube_wall = (20, -reach + lamp.tube_inset() + lamp.MIDDLE_WALL / 2, 20)
    assert measure.thickness(blocks["middle"], tube_wall, Y) == pytest.approx(lamp.MIDDLE_WALL)
    plate = (20, 0, lamp.PLATE / 2)
    assert measure.thickness(blocks["plate"], plate, Z) == pytest.approx(lamp.PLATE)
    roof = (0, 0, lamp.TOP_HEIGHT - lamp.ROOF / 2)
    assert measure.thickness(blocks["top"], roof, Z) == pytest.approx(lamp.ROOF)


def test_cable_notch_opens_the_bottom_edge_and_the_plate_slit_reaches_the_hole(lamp, blocks):
    bottom, plate = blocks["bottom"], blocks["plate"]
    reach = lamp.face_normal_offset()
    wall_mid = -reach + lamp.WALL / 2
    half = lamp.CABLE_SLOT_WIDTH / 2
    for z in (0.5, lamp.CABLE_SLOT_HEIGHT - 0.5):
        assert not bottom.is_inside((0, wall_mid, z))
        assert bottom.is_inside((half + 1, wall_mid, z))
    assert bottom.is_inside((0, wall_mid, lamp.CABLE_SLOT_HEIGHT + 1))
    # La ranura va del canto del frente al agujero; detrás del agujero la placa queda entera.
    z = lamp.PLATE / 2
    for y in (-reach + lamp.plate_inset() + 0.5, -reach / 2):
        assert not plate.is_inside((0, y, z))
        assert plate.is_inside((half + 1, y, z))
    assert plate.is_inside((0, 8, z))


def test_plate_drops_in_from_above(lamp, blocks):
    """La placa baja desde arriba hasta su sitio sin chocar con la carcasa."""
    seat = lamp.PLATE_TOP - lamp.PLATE
    for z in range(int(seat), int(lamp.BOTTOM_HEIGHT) + 2):
        overlap = blocks["bottom"] & (Pos(0, 0, z) * blocks["plate"])
        assert overlap is None or overlap.volume == pytest.approx(0, abs=1e-6), z


def test_plate_rests_on_the_ledge(lamp, blocks):
    lowered = Pos(0, 0, lamp.PLATE_TOP - lamp.PLATE - 0.5) * blocks["plate"]
    assert (blocks["bottom"] & lowered).volume > 0


def test_top_slots_go_through_the_wall(lamp, blocks):
    top = blocks["top"]
    reach = lamp.face_normal_offset()
    wall_mid = -reach + lamp.WALL / 2
    z = lamp.SLOT_BOTTOM + lamp.SLOT_LENGTH / 2
    assert not top.is_inside((0, wall_mid, z))  # centro de la ranura central
    assert top.is_inside((lamp.SLOT_PITCH / 2, wall_mid, z))  # entre dos ranuras


def test_joints_do_not_overlap(lamp):
    parts = lamp.assembly()
    for name in ("bottom", "top"):
        overlap = parts[name] & parts["middle"]
        assert overlap is None or overlap.volume == pytest.approx(0, abs=1e-6), name


def test_tube_rests_on_both_seats(lamp):
    parts = lamp.assembly()
    assert (parts["bottom"] & (Pos(0, 0, -0.5) * parts["middle"])).volume > 0
    assert (parts["top"] & (Pos(0, 0, 0.5) * parts["middle"])).volume > 0


def test_nothing_opaque_reaches_behind_the_visible_tube(lamp):
    parts = lamp.assembly()
    window_top = lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT
    assert parts["bottom"].bounding_box().max.Z == pytest.approx(lamp.BOTTOM_HEIGHT)
    assert parts["top"].bounding_box().min.Z == pytest.approx(window_top)


def test_joint_skirt_clearance_and_tube(lamp):
    """De fuera a dentro a media altura de cada encaje: falda, holgura y tubo."""
    assembled = lamp.build()
    reach = lamp.face_normal_offset()
    lower = lamp.BOTTOM_HEIGHT - lamp.JOINT_DEPTH / 2
    upper = lamp.BOTTOM_HEIGHT + lamp.MIDDLE_HEIGHT + lamp.JOINT_DEPTH / 2
    for z in (lower, upper):
        # x = 20 queda fuera del corte del cable y, en la tapa, por debajo de las ranuras.
        skirt = (20, -reach + lamp.SKIRT / 2, z)
        gap = (20, -reach + lamp.SKIRT + lamp.CLEARANCE_PRESS / 2, z)
        tube = (20, -reach + lamp.tube_inset() + lamp.MIDDLE_WALL / 2, z)
        assert measure.thickness(assembled, skirt, Y) == pytest.approx(lamp.SKIRT)
        assert measure.gap(assembled, gap, Y) == pytest.approx(lamp.CLEARANCE_PRESS)
        assert measure.thickness(assembled, tube, Y) == pytest.approx(lamp.MIDDLE_WALL)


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
    clear = inscribed - 2 * (lamp.tube_inset() + lamp.MIDDLE_WALL)
    assert (clear - lamp.BULB_DIAMETER) / 2 >= 15


def test_bottom_block_wraps_the_sunk_part_of_the_socket(lamp):
    """La carcasa llega hasta la boca del casquillo como mucho y le deja sitio alrededor."""
    socket_mouth = lamp.PLATE_TOP + lamp.SOCKET_LENGTH
    assert lamp.BOTTOM_HEIGHT == pytest.approx(lamp.PLATE_TOP + lamp.SOCKET_SINK)
    assert lamp.BOTTOM_HEIGHT <= socket_mouth
    # Diámetro del círculo inscrito en la planta, menos las dos paredes.
    clear = (lamp.LONG_SIDE + 2 * lamp.CORNER_CUT) / math.sqrt(3) - 2 * lamp.WALL
    assert (clear - lamp.SOCKET_DIAMETER) / 2 >= 10
