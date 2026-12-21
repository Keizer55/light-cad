"""Horizontal lens stand: a low base with two U-cradles holding a lens on its side.

Parametric catalogue template. The defaults are the orientative Sony FE 50
f/1.8 values estimated from a product photo on 2026-12-21; set the diameters
and support positions from caliper measures of the real lens before printing.

Run from the repository root:
    python projects/lens-stand/part.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box, Plane, Polygon, Pos, extrude

from light_cad.export import export_all

# --- Lens measures (mm), from calipers on the real lens ---
FRONT_DIAMETER = 67.7  # mm, barrel diameter at the front support band
REAR_DIAMETER = 61.3  # mm, barrel diameter at the rear support band
FRONT_SUPPORT_FROM_END = 16.8  # mm, front cradle centre from the base front end
REAR_SUPPORT_FROM_END = 62.6  # mm, rear cradle centre from the base front end

# --- Stand design (mm) ---
BASE_LENGTH = 96.0  # mm, along the lens axis (X)
BASE_WIDTH = 86.0  # mm, across the lens axis (Y)
BASE_THICKNESS = 6.0  # mm, base plate thickness (Z)
AXIS_HEIGHT = 44.0  # mm, lens axis height above the table
RADIAL_CLEARANCE = 0.8  # mm, saddle radius over barrel radius, for a felt/rubber pad
SADDLE_HALF_ANGLE = 55.0  # degrees from vertical, how far each U-cradle wraps
FRONT_CRADLE_WIDTH = 10.0  # mm, front cradle width along the axis
REAR_CRADLE_WIDTH = 12.0  # mm, rear cradle width along the axis
SLOT_WIDTH = 28.0  # mm, central channel width in the base
SLOT_MARGIN = 10.0  # mm, solid base left at each end of the channel

NAME = "lens-stand"  # base name of the exported files


def _cradle(center_x, width, diameter, outer_half_width):
    """One U-cradle: a YZ profile extruded along X, sitting on the base."""
    radius = diameter / 2 + RADIAL_CLEARANCE
    half = math.radians(SADDLE_HALF_ANGLE)
    profile = [(-outer_half_width, 0)]
    steps = 24
    for i in range(steps + 1):
        angle = -half + 2 * half * i / steps
        profile.append(
            (radius * math.sin(angle), AXIS_HEIGHT - radius * math.cos(angle))
        )
    profile.append((outer_half_width, 0))
    face = Plane.YZ.offset(center_x - width / 2) * Polygon(*profile, align=None)
    return extrude(face, amount=width)


def build():
    """Return the solid without exporting; tests call this directly."""
    if not 0 < FRONT_SUPPORT_FROM_END < REAR_SUPPORT_FROM_END < BASE_LENGTH:
        raise ValueError("support positions must lie inside the base, front first")
    if AXIS_HEIGHT - max(FRONT_DIAMETER, REAR_DIAMETER) / 2 <= BASE_THICKNESS:
        raise ValueError("lens barrel would touch the base; raise AXIS_HEIGHT")

    front_x = FRONT_SUPPORT_FROM_END - BASE_LENGTH / 2
    rear_x = REAR_SUPPORT_FROM_END - BASE_LENGTH / 2

    base = Pos(0, 0, BASE_THICKNESS / 2) * Box(BASE_LENGTH, BASE_WIDTH, BASE_THICKNESS)
    channel = Pos(0, 0, BASE_THICKNESS / 2) * Box(
        BASE_LENGTH - 2 * SLOT_MARGIN, SLOT_WIDTH, BASE_THICKNESS + 0.2
    )
    part = base - channel
    for center_x, width, diameter in (
        (front_x, FRONT_CRADLE_WIDTH, FRONT_DIAMETER),
        (rear_x, REAR_CRADLE_WIDTH, REAR_DIAMETER),
    ):
        outer_half = min(BASE_WIDTH / 2 - 4, diameter / 2 + 6)
        part += _cradle(center_x, width, diameter, outer_half)
    return part


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
