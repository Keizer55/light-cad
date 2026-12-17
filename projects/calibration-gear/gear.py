"""Printed-gear backlash coupon: three spur pairs (20 and 30 teeth) and one plate for the shafts.

Harness of the probe threads-gears-coupons (docs/probes/threads-gears-coupons.md). The three pairs
differ only in backlash; the plate holds any of them at the same centre distance, on two 5 mm
steel pins. Spec and reasons in README.md, written with the threads-gears skill.

Backlash below is for the PAIR, measured along the line of action, which is what py_gearworks
takes (each gear gets half). The play at the pitch circle is that divided by cos(pressure angle).

Everything prints flat, gear axes vertical, no supports.

Run from the repo root:
    python projects\\calibration-gear\\gear.py
"""

import math
import sys
from pathlib import Path

# Lets the script import light_cad/ when it is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import py_gearworks as pgw
from build123d import Align, Box, Compound, Cylinder, Pos

from light_cad.export import export_all
from light_cad.label import raised_text
from light_cad.tolerances import hole_diameter

# --- Design parameters (mm) ---
MODULE = 1.5  # mm, module of both gears
PINION_TEETH = 20  # teeth of the pinion
WHEEL_TEETH = 30  # teeth of the wheel
PRESSURE_ANGLE = 20.0  # degrees
FACE_WIDTH = 9.0  # mm, face width of both gears
BACKLASHES = (0.10, 0.25, 0.40)  # mm, backlash of the pair along the line of action, one pair each
PIN_DIAMETER = 5.0  # mm, nominal diameter of the steel shaft pins
PLATE_LENGTH = 90.0  # mm, plate length (X)
PLATE_WIDTH = 58.0  # mm, plate width (Y)
PLATE_THICKNESS = 8.0  # mm, plate thickness, the depth the pins sit in
BOSS_DIAMETER = 9.0  # mm, raised ring around each pin hole that keeps the gear off the plate
BOSS_HEIGHT = 0.6  # mm, height of the rings (3 layers of 0.2)
LABEL_SIZE = 3.5  # mm, label font height
LABEL_HEIGHT = 0.6  # mm, label relief (3 layers of 0.2)
LABEL_X = 7.9  # mm, label centre from the gear axis, in the flat ring inside the teeth
PRINT_GAP = 4.0  # mm, clear space between printed parts

NAME = "calibration-gear"  # base name of the exported files

# --- Derived ---
BORE_DIAMETER = hole_diameter(PIN_DIAMETER)  # mm, gear bore: uses HOLE_OVERSIZE, uncalibrated
PIN_HOLE_DIAMETER = hole_diameter(PIN_DIAMETER)  # mm, pin holes in the plate
CENTRE_DISTANCE = MODULE * (PINION_TEETH + WHEEL_TEETH) / 2  # mm, 37.5
PINION_TIP_RADIUS = MODULE * (PINION_TEETH + 2) / 2  # mm, 16.5
WHEEL_TIP_RADIUS = MODULE * (WHEEL_TEETH + 2) / 2  # mm, 24
PLATE_CENTRE_X = CENTRE_DISTANCE / 2  # mm, the plate is centred between the two pins
WHEEL_ROW_Y = -(PLATE_WIDTH / 2 + PRINT_GAP + WHEEL_TIP_RADIUS)  # mm, row of printed wheels
PINION_ROW_Y = WHEEL_ROW_Y - WHEEL_TIP_RADIUS - PRINT_GAP - PINION_TIP_RADIUS  # mm, printed pinions
COLUMN_PITCH = 2 * WHEEL_TIP_RADIUS + PRINT_GAP  # mm, distance between printed gears in a row


def label(backlash: float) -> str:
    return f"{backlash:.2f}"


def _finish(gear, centre_x: float, backlash: float):
    """Move the gear's bottom to z=0, cut its bore and add its label."""
    gear = Pos(0, 0, -gear.bounding_box().min.Z) * gear
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    gear -= Pos(centre_x, 0, -1) * Cylinder(BORE_DIAMETER / 2, FACE_WIDTH + 2, align=low)
    gear += raised_text(
        label(backlash), LABEL_SIZE, LABEL_HEIGHT, centre_x + LABEL_X, 0, FACE_WIDTH
    )
    return gear


def assembled(index: int):
    """(pinion, wheel) of pair `index` meshed: pinion at the origin, wheel at CENTRE_DISTANCE."""
    backlash = BACKLASHES[index]
    coefficient = backlash / MODULE / 2  # per gear, as a fraction of the module; mesh_to sums both
    angle = math.radians(PRESSURE_ANGLE)
    pinion = pgw.SpurGear(number_of_teeth=PINION_TEETH, module=MODULE, height=FACE_WIDTH,
                          pressure_angle=angle, backlash=coefficient)
    wheel = pgw.SpurGear(number_of_teeth=WHEEL_TEETH, module=MODULE, height=FACE_WIDTH,
                         pressure_angle=angle, backlash=coefficient)
    wheel.mesh_to(pinion)  # places and phases the wheel; the pinion stays at the origin
    return (
        _finish(pinion.build_part(), 0.0, backlash),
        _finish(wheel.build_part(), CENTRE_DISTANCE, backlash),
    )


def plate():
    """The plate with its two pin holes (axes at x=0 and x=CENTRE_DISTANCE, y=0) and rings."""
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    body = Pos(PLATE_CENTRE_X, 0, 0) * Box(
        PLATE_LENGTH, PLATE_WIDTH, PLATE_THICKNESS, align=low
    )
    for x in (0.0, CENTRE_DISTANCE):
        body += Pos(x, 0, PLATE_THICKNESS - 0.1) * Cylinder(
            BOSS_DIAMETER / 2, BOSS_HEIGHT + 0.1, align=low
        )
    for x in (0.0, CENTRE_DISTANCE):
        body -= Pos(x, 0, -1) * Cylinder(
            PIN_HOLE_DIAMETER / 2, PLATE_THICKNESS + BOSS_HEIGHT + 2, align=low
        )
    return body


def print_positions(index: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """(x, y) where the axes of pinion and wheel of pair `index` go on the printing plate."""
    x = index * COLUMN_PITCH
    return (x, PINION_ROW_Y), (x, WHEEL_ROW_Y)


def build():
    """Return the solid without exporting; the tests call it directly."""
    parts = [plate()]
    for i in range(len(BACKLASHES)):
        pinion, wheel = assembled(i)
        (px, py), (wx, wy) = print_positions(i)
        parts.append(Pos(px, py, 0) * pinion)
        parts.append(Pos(wx - CENTRE_DISTANCE, wy, 0) * wheel)
    return Compound(parts)


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
