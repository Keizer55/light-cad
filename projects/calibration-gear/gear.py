"""Gear coupon: three spur pairs (module 1.5, 20 and 30 teeth) at three backlash values.

Harness of the thread-gear-fit probe (docs/probes/thread-gear-fit.md). Every pair is the same
except its backlash (0.10, 0.20 and 0.30 mm along the line of action), raised on both gears and on
the plate next to the pair. The plate carries six printed pins at the theoretical centre distance;
each pair is turned by hand on its own pins.

Geometry from py_gearworks (probe threads-gears-library), as the threads-gears skill says: the
backlash is a coefficient of the module per gear, and mesh_to() adds both gears' coefficients.

Gears and plate print flat, in the same job: gears with their bore chamfer on the bed, the plate
with its pins up. The pin slop is the same for every pair, so the pairs compare among themselves
even if it adds to the absolute play.

Run from the repo root:
    python projects\\calibration-gear\\gear.py
"""

import math
import sys
from pathlib import Path

# Lets the script import light_cad/ when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import py_gearworks as pgw
from build123d import Align, Box, Compound, Cone, Cylinder, Pos

from light_cad.export import export_all
from light_cad.label import raised_text
from light_cad.tolerances import CLEARANCE_LOOSE, hole_diameter

# --- Design parameters (mm) ---
GEAR_MODULE = 1.5  # mm, module of every gear
PINION_TEETH = 20  # teeth of each pinion
WHEEL_TEETH = 30  # teeth of each wheel
PRESSURE_ANGLE = 20.0  # degrees, pressure angle of every gear
GEAR_FACE = 6.0  # mm, face width (gear thickness)
FIRST_BACKLASH = 0.10  # mm, backlash of the first pair, along the line of action
LAST_BACKLASH = 0.30  # mm, backlash of the last pair
BACKLASH_STEP = 0.10  # mm, step between neighbouring pairs
PIN_DIAMETER = 5.0  # mm, diameter of the printed pins
PIN_ABOVE_GEAR = 1.5  # mm, how far each pin sticks out above its gear
PIN_CHAMFER = 0.4  # mm, 45 degree chamfer on each pin tip
COLLAR_DIAMETER = 8.0  # mm, collar at the foot of each pin, so a gear does not rub the plate
COLLAR_HEIGHT = 1.0  # mm, height of the collar
BORE_CHAMFER = 0.4  # mm, 45 degree chamfer on the bed side of each gear bore (elephant foot)
PLATE_THICKNESS = 3.0  # mm, thickness of the pin plate
PLATE_MARGIN = 4.0  # mm, from the outside of the gears to the plate edge
PAIR_PITCH = 54.0  # mm, distance between neighbouring pairs on the plate (along Y)
LABEL_SIZE = 4.5  # mm, font height of the labels (capitals about 3.3)
LABEL_HEIGHT = 0.6  # mm, relief of the labels (3 layers of 0.2)
GEAR_LABEL_OFFSET = 6.8  # mm, from the gear axis to the centre of its label (along Y)
PRINT_GAP = 5.0  # mm, between the plate and the loose gears, and between loose gears

NAME = "calibration-gear"  # base name of the exported files

# --- Derived values ---
PAIR_COUNT = round((LAST_BACKLASH - FIRST_BACKLASH) / BACKLASH_STEP) + 1
BACKLASHES = tuple(round(FIRST_BACKLASH + i * BACKLASH_STEP, 3) for i in range(PAIR_COUNT))
CENTRE_DISTANCE = GEAR_MODULE * (PINION_TEETH + WHEEL_TEETH) / 2  # mm, theoretical (37.5)
PINION_OUTER_R = GEAR_MODULE * (PINION_TEETH / 2 + 1)  # mm, addendum radius (16.5)
WHEEL_OUTER_R = GEAR_MODULE * (WHEEL_TEETH / 2 + 1)  # mm, addendum radius (24.0)
BORE_DIAMETER = hole_diameter(PIN_DIAMETER + 2 * CLEARANCE_LOOSE)  # mm, modelled gear bore
PINION_X = PLATE_MARGIN + PINION_OUTER_R  # mm, X of the pinion pins on the plate
WHEEL_X = PINION_X + CENTRE_DISTANCE  # mm, X of the wheel pins on the plate
PLATE_LENGTH = WHEEL_X + WHEEL_OUTER_R + PLATE_MARGIN  # mm, plate size along X
PLATE_WIDTH = 2 * (PLATE_MARGIN + WHEEL_OUTER_R) + (PAIR_COUNT - 1) * PAIR_PITCH  # mm, along Y
GEAR_Z = PLATE_THICKNESS + COLLAR_HEIGHT  # mm, where a gear sits on its collar
CENTRED = (Align.CENTER, Align.CENTER, Align.MIN)


def pair_y(index: int) -> float:
    """Y of the axes of pair `index` on the plate."""
    return PLATE_MARGIN + WHEEL_OUTER_R + index * PAIR_PITCH


def label(backlash: float) -> str:
    return f"{backlash:.2f}"


def gear_pair(backlash: float):
    """The pinion at the origin and the wheel meshed to it on +X, as py_gearworks places them."""
    coef = backlash / GEAR_MODULE / 2  # per gear, x module; mesh_to sums both
    gears = [
        pgw.SpurGear(
            number_of_teeth=teeth,
            module=GEAR_MODULE,
            height=GEAR_FACE,
            pressure_angle=math.radians(PRESSURE_ANGLE),
            backlash=coef,
        )
        for teeth in (PINION_TEETH, WHEEL_TEETH)
    ]
    gears[1].mesh_to(gears[0])
    return gears


def finish(gear_part, axis_x: float, axis_y: float, backlash: float):
    """Bore with its bed-side chamfer and the raised label, about the axis (axis_x, axis_y)."""
    bore_r = BORE_DIAMETER / 2
    part = gear_part - Pos(axis_x, axis_y, GEAR_FACE / 2) * Cylinder(bore_r, GEAR_FACE + 2)
    part -= Pos(axis_x, axis_y, -1.0) * Cone(
        bore_r + BORE_CHAMFER + 1.0, bore_r, BORE_CHAMFER + 1.0, align=CENTRED
    )
    part += raised_text(
        label(backlash), LABEL_SIZE, LABEL_HEIGHT, axis_x, axis_y + GEAR_LABEL_OFFSET, GEAR_FACE
    )
    return part


def meshed_pair(index: int):
    """Pair `index` as assembled on its plate pins (z from GEAR_Z), wheel phased to mesh."""
    backlash = BACKLASHES[index]
    pinion, wheel = gear_pair(backlash)
    wx, wy = float(wheel.center[0]), float(wheel.center[1])
    pinion_part = finish(pinion.build_part(), 0.0, 0.0, backlash)
    wheel_part = finish(wheel.build_part(), wx, wy, backlash)
    place = Pos(PINION_X, pair_y(index), GEAR_Z)
    return place * pinion_part, place * wheel_part


def plate():
    """The pin plate: six pins with collars, and the backlash of each pair next to it."""
    body = Box(PLATE_LENGTH, PLATE_WIDTH, PLATE_THICKNESS, align=(Align.MIN,) * 3)
    pin_height = COLLAR_HEIGHT + GEAR_FACE + PIN_ABOVE_GEAR
    for i, backlash in enumerate(BACKLASHES):
        y = pair_y(i)
        for x in (PINION_X, WHEEL_X):
            body += Pos(x, y, PLATE_THICKNESS - 0.2) * Cylinder(
                COLLAR_DIAMETER / 2, COLLAR_HEIGHT + 0.2, align=CENTRED
            )
            body += Pos(x, y, PLATE_THICKNESS) * Cylinder(
                PIN_DIAMETER / 2, pin_height - PIN_CHAMFER, align=CENTRED
            )
            body += Pos(x, y, PLATE_THICKNESS + pin_height - PIN_CHAMFER) * Cone(
                PIN_DIAMETER / 2, PIN_DIAMETER / 2 - PIN_CHAMFER, PIN_CHAMFER, align=CENTRED
            )
        body += raised_text(
            label(backlash),
            LABEL_SIZE,
            LABEL_HEIGHT,
            PINION_X,
            y + PINION_OUTER_R + 2.0 + LABEL_SIZE / 2,
            PLATE_THICKNESS,
        )
    return body


def loose_gears():
    """The six gears flat on the bed beside the plate: wheels in one column, pinions in another."""
    wheel_x = PLATE_LENGTH + PRINT_GAP + WHEEL_OUTER_R
    pinion_x = wheel_x + WHEEL_OUTER_R + PRINT_GAP + PINION_OUTER_R
    parts = []
    for i, backlash in enumerate(BACKLASHES):
        pinion, wheel = gear_pair(backlash)
        wx, wy = float(wheel.center[0]), float(wheel.center[1])
        y = pair_y(i)
        parts.append(Pos(pinion_x, y, 0) * finish(pinion.build_part(), 0.0, 0.0, backlash))
        parts.append(Pos(wheel_x - wx, y - wy, 0) * finish(wheel.build_part(), wx, wy, backlash))
    return parts


def build():
    """Returns the print layout without exporting; tests call it directly."""
    return Compound([plate(), *loose_gears()])


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
