"""Medidas críticas de projects/calibration-clearance/: la holgura de cada par pin-alojamiento."""

import pytest

pytest.importorskip("build123d")

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402

X, Z = (1, 0, 0), (0, 0, 1)
BED = 256.0  # mm, de docs/printer.md
EXPECTED = (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50)


@pytest.fixture(scope="module")
def clearance():
    return load_module("calibration-clearance")


@pytest.fixture(scope="module")
def part(built):
    return built("calibration-clearance")


def shaft(clearance, part, i):
    point = (clearance.pin_x(i), clearance.PIN_Y, clearance.PIN_LENGTH / 2)
    return measure.thickness(part, point, X)


def test_is_valid_with_one_plate_and_nine_loose_pins(part):
    assert part.is_valid
    assert len(part.solids()) == 10  # la placa de alojamientos y 9 pines sueltos


def test_nine_pairs_from_010_to_050_in_steps_of_005(clearance):
    assert clearance.CLEARANCES == pytest.approx(EXPECTED)


def test_every_pin_has_the_same_shaft(clearance, part):
    for i in range(clearance.PAIR_COUNT):
        assert shaft(clearance, part, i) == pytest.approx(clearance.PIN_DIAMETER, abs=0.001)


def test_every_socket_is_pin_plus_twice_its_clearance(clearance, part):
    for i, expected in enumerate(EXPECTED):
        hole = measure.hole_at(part, (clearance.socket_x(i), clearance.SOCKET_Y, 0), Z)
        per_side = (hole.diameter - shaft(clearance, part, i)) / 2
        assert per_side == pytest.approx(expected, abs=0.001)
        # Pasante: el cilindro mide el grosor menos el chaflán del lado de la cama.
        assert hole.length == pytest.approx(clearance.SOCKET_THICKNESS - clearance.LEAD_CHAMFER)


def test_there_are_exactly_nine_sockets_and_no_oversize(clearance, part):
    assert len(measure.holes(part, Z)) == clearance.PAIR_COUNT
    # Sin HOLE_OVERSIZE: la medida ya incluye lo que la impresora cierra el agujero.
    assert clearance.SOCKET_DIAMETERS[0] == pytest.approx(clearance.PIN_DIAMETER + 0.2)


def test_head_is_wider_than_any_socket_so_it_never_falls_through(clearance):
    assert clearance.HEAD_DIAMETER > clearance.SOCKET_DIAMETERS[-1] + 2
    # Cono a 45°: el voladizo bajo la cabeza se imprime sin soportes.
    cone = (clearance.HEAD_DIAMETER - clearance.PIN_DIAMETER) / 2
    assert clearance.CONE_HEIGHT == pytest.approx(cone)


def test_pins_stay_clear_of_the_plate_and_of_each_other(clearance, part):
    boxes = sorted((s.bounding_box() for s in part.solids()), key=lambda b: b.size.X)
    plate, pins = boxes[-1], boxes[:-1]
    assert len(pins) == clearance.PAIR_COUNT
    assert plate.max.Y < min(b.min.Y for b in pins)
    boxes = sorted(pins, key=lambda b: b.min.X)
    for left, right in zip(boxes, boxes[1:], strict=False):
        assert right.min.X - left.max.X >= 1.0


def test_fits_the_bed(part):
    length, depth, _ = measure.size(part)
    assert max(length, depth) < BED


def test_lead_chamfer_exists_on_pin_tip_and_socket_bed_edge(clearance, part):
    c = clearance.LEAD_CHAMFER
    assert 0 < c < clearance.SOCKET_THICKNESS / 4  # no toca el tramo de contacto
    z = 0.05  # dentro del chaflán
    for i in range(clearance.PAIR_COUNT):
        shaft_mid = shaft(clearance, part, i)
        tip = measure.thickness(part, (clearance.pin_x(i), clearance.PIN_Y, z), X)
        assert tip == pytest.approx(shaft_mid - 2 * (c - z), abs=0.001)
        d = clearance.SOCKET_DIAMETERS[i]
        mouth = measure.gap(part, (clearance.socket_x(i), clearance.SOCKET_Y, z), X)
        assert mouth == pytest.approx(d + 2 * (c - z), abs=0.001)
        # Por encima del chaflán la holgura es la modelada; la boca superior no tiene chaflán.
        for height in (c + 0.1, clearance.SOCKET_THICKNESS - 0.05):
            width = measure.gap(part, (clearance.socket_x(i), clearance.SOCKET_Y, height), X)
            assert width == pytest.approx(d, abs=0.001)
    # El chaflán no cambia el recuento de agujeros.
    assert len(measure.holes(part, Z)) == clearance.PAIR_COUNT
