"""Printed-thread clearance coupon: an M10x1.5 bolt and a Tr12x3 bolt, four nuts for each.

Harness of the probe threads-gears-coupons (docs/probes/threads-gears-coupons.md). Every nut of a
profile differs from the others only in clearance; the bolt of the profile is the same for all.
Spec and reasons in README.md, written with the threads-gears skill.

Clearance below is the radial clearance of the PAIR: the bolt's compensation (BOLT_COMPENSATION)
plus the nut's. bd_warehouse moves the whole profile radially (pitch unchanged), so the gap on each
flank is the radial value times tan(half the thread angle): 0.115 mm per 0.20 mm on ISO (60 deg),
0.054 mm on Tr (30 deg).

Bolts print head down and nuts flat, every thread axis vertical, no supports.

Run from the repo root:
    python projects\\calibration-thread\\thread.py
"""

import math
import sys
from pathlib import Path

# Lets the script import light_cad/ when it is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from bd_warehouse.thread import IsoThread, MetricTrapezoidalThread
from build123d import Align, Compound, Cone, Cylinder, Pos, RegularPolygon, extrude

from light_cad.export import export_all
from light_cad.label import raised_text

# --- Design parameters (mm) ---
ISO_DIAMETER = 10.0  # mm, M10 major diameter
ISO_PITCH = 1.5  # mm, M10 coarse pitch
ISO_CLEARANCES = (0.10, 0.20, 0.30, 0.40)  # mm, radial clearance of the pair, one nut each
ISO_NUT_HEIGHT = 10.0  # mm, height of the M10 nuts
ISO_LEAD_CHAMFER = 0.8  # mm, 45 deg lead-in on the M10 bolt tip and nut mouths
TR_DIAMETER = 12.0  # mm, Tr12x3 major diameter (ISO 2904)
TR_PITCH = 3.0  # mm, Tr12x3 pitch
TR_CLEARANCES = (0.20, 0.35, 0.50, 0.65)  # mm, radial clearance of the pair, one nut each
TR_NUT_HEIGHT = 12.0  # mm, height of the Tr12 nuts
TR_LEAD_CHAMFER = 1.5  # mm, 45 deg lead-in on the Tr12 bolt tip and nut mouths
BOLT_COMPENSATION = 0.10  # mm, radial compensation of both bolts; the nut takes the rest
BOLT_THREAD_LENGTH = 30.0  # mm, threaded length of both bolts
HEAD_HEIGHT = 6.0  # mm, height of the bolt heads
HEX_ACROSS_FLATS = 22.0  # mm, across flats of bolt heads and nuts
LABEL_SIZE = 3.5  # mm, label font height
LABEL_HEIGHT = 0.6  # mm, label relief (3 layers of 0.2)
LABEL_Y = 8.6  # mm, label centre, from the axis, in the flat ring around the thread
PITCH_X = 29.0  # mm, distance between axes of neighbouring parts in a row
PITCH_Y = 30.0  # mm, distance between the M10 row and the Tr12 row

NAME = "calibration-thread"  # base name of the exported files

# --- Derived ---
HEX_RADIUS = HEX_ACROSS_FLATS / math.sqrt(3)  # mm, circumradius of the hexagon
FAMILIES = ("M10", "Tr12")


def family(name: str) -> dict:
    """Parameters of one thread profile by name ("M10" or "Tr12")."""
    if name == "M10":
        return dict(name=name, diameter=ISO_DIAMETER, pitch=ISO_PITCH, clearances=ISO_CLEARANCES,
                    nut_height=ISO_NUT_HEIGHT, chamfer=ISO_LEAD_CHAMFER, row=0)
    if name == "Tr12":
        return dict(name=name, diameter=TR_DIAMETER, pitch=TR_PITCH, clearances=TR_CLEARANCES,
                    nut_height=TR_NUT_HEIGHT, chamfer=TR_LEAD_CHAMFER, row=1)
    raise ValueError(name)


def nut_compensation(clearance: float) -> float:
    """Radial compensation of the nut for a pair clearance."""
    return round(clearance - BOLT_COMPENSATION, 6)


def minor_radius(fam: dict) -> float:
    """Crest radius of an internal thread (root of an external one), uncompensated."""
    if fam["name"] == "M10":
        return (fam["diameter"] - 2 * (5 / 8) * (fam["pitch"] / 2) / math.tan(math.radians(30))) / 2
    return fam["diameter"] / 2 - fam["pitch"] / 2


def bolt_crest_diameter(fam: dict) -> float:
    """Nominal diameter over the crests of the bolt."""
    return fam["diameter"] - 2 * BOLT_COMPENSATION


def nut_crest_bore(fam: dict, clearance: float) -> float:
    """Nominal bore at the crests of the nut for a pair clearance."""
    return 2 * (minor_radius(fam) + nut_compensation(clearance))


def axis(fam: dict, index: int | None) -> tuple[float, float]:
    """(x, y) of a part's axis: `index` None is the bolt, 0..3 the nuts."""
    return (0.0 if index is None else PITCH_X * (index + 1)), fam["row"] * PITCH_Y


def thread_loops(fam: dict, external: bool, compensation: float):
    """The library thread as (root radius, interference, [solids]). Ends are faded."""
    kwargs = dict(external=external, end_finishes=("fade", "fade"),
                  manufacturing_compensation=compensation)
    if fam["name"] == "M10":
        length = BOLT_THREAD_LENGTH if external else fam["nut_height"]
        th = IsoThread(fam["diameter"], fam["pitch"], length, **kwargs)
    else:
        length = BOLT_THREAD_LENGTH if external else fam["nut_height"]
        th = MetricTrapezoidalThread("12x3", length, **kwargs)
    loops = list(th.solids())
    return th.root_radius, th.interference, loops[0].fuse(*loops[1:])


def hexagon(height: float):
    return extrude(RegularPolygon(HEX_RADIUS, 6), amount=height)


def bolt(fam: dict):
    """A bolt standing on its head at the origin: hex head, then core and thread up the axis."""
    root, interference, thread = thread_loops(fam, True, BOLT_COMPENSATION)
    # The core sits inside the thread's interference band; flush with the root OCCT can return a
    # valid solid without the thread.
    core_radius = root - BOLT_COMPENSATION - interference / 2
    top = HEAD_HEIGHT + BOLT_THREAD_LENGTH
    body = hexagon(HEAD_HEIGHT)
    body += Pos(0, 0, HEAD_HEIGHT - 0.5) * Cylinder(
        core_radius, BOLT_THREAD_LENGTH + 0.5, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )
    body = body.fuse(Pos(0, 0, HEAD_HEIGHT) * thread)
    # 45 deg lead-in on the tip.
    major = fam["diameter"] / 2 - BOLT_COMPENSATION
    c = fam["chamfer"]
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    cutter = Pos(0, 0, top - c) * Cylinder(major + 1, c + 1, align=low) - Pos(
        0, 0, top - c
    ) * Cone(major, major - c - 1, c + 1, align=low)
    body = body - cutter
    body += raised_text(fam["name"], LABEL_SIZE, LABEL_HEIGHT, 0, LABEL_Y, HEAD_HEIGHT)
    return body.clean()


def nut(fam: dict, clearance: float):
    """A nut lying flat on z=0 with its axis at the origin: hex body, threaded bore, label."""
    comp = nut_compensation(clearance)
    root, interference, thread = thread_loops(fam, False, comp)
    height = fam["nut_height"]
    bore = root + comp + interference / 2
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    body = hexagon(height) - Pos(0, 0, -1) * Cylinder(bore, height + 2, align=low)
    body = body.fuse(thread)
    crest = minor_radius(fam) + comp
    c = fam["chamfer"]
    top = Pos(0, 0, height - c) * Cone(crest, crest + c + 1, c + 1, align=low)
    bottom = Pos(0, 0, -1) * Cone(crest + c + 1, crest, c + 1, align=low)
    body = body - top - bottom
    body += raised_text(f"{clearance:.2f}", LABEL_SIZE, LABEL_HEIGHT, 0, LABEL_Y, height)
    return body.clean()


def build():
    """Return the solid without exporting; the tests call it directly."""
    parts = []
    for name in FAMILIES:
        fam = family(name)
        x, y = axis(fam, None)
        parts.append(Pos(x, y, 0) * bolt(fam))
        for i, clearance in enumerate(fam["clearances"]):
            x, y = axis(fam, i)
            parts.append(Pos(x, y, 0) * nut(fam, clearance))
    return Compound(parts)


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
