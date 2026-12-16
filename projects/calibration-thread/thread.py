"""Thread coupon: one bolt and four nuts per size (ISO M8x1.25 and trapezoidal Tr10x2).

Harness of the thread-gear-fit probe (docs/probes/thread-gear-fit.md). Each bolt is modelled at its
nominal size (no allowance); each nut carries the whole radial clearance of the pair, one value per
nut (0.10 to 0.40 mm), raised on its tab. Every nut is tried on its own bolt by hand.

Geometry from bd_warehouse (probe threads-gears-library), built as the threads-gears skill says:
the bolt core and the nut bore sit inside the thread's `interference` band, or OCCT returns an
empty fuse without an error.

Everything prints with the thread axis vertical: bolts standing on their heads, nuts flat with the
tab on the bed. Each nut mouth and the bolt tip get a 45 degree lead-in.

Run from the repo root:
    python projects\\calibration-thread\\thread.py
"""

import sys
from pathlib import Path

# Lets the script import light_cad/ when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from bd_warehouse.thread import IsoThread, MetricTrapezoidalThread
from build123d import Align, Box, Compound, Cone, Cylinder, Pos, RegularPolygon, extrude

from light_cad.export import export_all
from light_cad.label import raised_text

# --- Design parameters (mm) ---
ISO_DIAMETER = 8.0  # mm, nominal major diameter of the ISO thread (M8)
ISO_PITCH = 1.25  # mm, pitch of the ISO thread (coarse M8)
TR_DIAMETER = 10.0  # mm, nominal diameter of the trapezoidal thread (Tr10)
TR_PITCH = 2.0  # mm, pitch of the trapezoidal thread (Tr10x2, ISO 2904)
FIRST_CLEARANCE = 0.10  # mm, radial clearance of the pair carried by the first nut
LAST_CLEARANCE = 0.40  # mm, radial clearance of the pair carried by the last nut
CLEARANCE_STEP = 0.10  # mm, step between neighbouring nuts
BOLT_THREAD_LENGTH = 15.0  # mm, threaded length of each bolt above its head
HEAD_HEIGHT = 5.0  # mm, height of the bolt head (on the bed)
ISO_HEAD_AF = 13.0  # mm, across flats of the M8 bolt head
TR_HEAD_AF = 17.0  # mm, across flats of the Tr10 bolt head
NUT_HEIGHT = 8.0  # mm, height of every nut (engaged length)
ISO_NUT_AF = 16.0  # mm, across flats of the M8 nuts
TR_NUT_AF = 20.0  # mm, across flats of the Tr10 nuts
LEAD_CHAMFER = 0.6  # mm, 45 degree lead-in at both nut mouths
CORE_EMBED = 0.5  # mm, how far the bolt core goes into the head, so they fuse
TAB_WIDTH = 16.0  # mm, width of the label tab (along X)
TAB_LENGTH = 9.0  # mm, how far the tab sticks out of the nut flat (along -Y)
TAB_THICKNESS = 2.4  # mm, thickness of the tab, on the bed (12 layers of 0.2)
LABEL_SIZE = 4.5  # mm, font height of the labels (capitals about 3.3)
LABEL_HEIGHT = 0.6  # mm, relief of the labels (3 layers of 0.2)
NUT_PITCH = 27.0  # mm, distance between centres of neighbouring parts in a row
ROW_PITCH = 38.0  # mm, distance between the M8 row and the Tr10 row

NAME = "calibration-thread"  # base name of the exported files

# --- Derived values ---
NUT_COUNT = round((LAST_CLEARANCE - FIRST_CLEARANCE) / CLEARANCE_STEP) + 1
CLEARANCES = tuple(round(FIRST_CLEARANCE + i * CLEARANCE_STEP, 3) for i in range(NUT_COUNT))
SIZES = {
    # size: (row Y, head across flats, nut across flats)
    "M8": (0.0, ISO_HEAD_AF, ISO_NUT_AF),
    "Tr10": (ROW_PITCH, TR_HEAD_AF, TR_NUT_AF),
}


def thread(size: str, length: float, external: bool, allowance: float, ends: tuple[str, str]):
    """The bare thread of `size` from z=0 to `length`, as bd_warehouse builds it."""
    if size == "M8":
        return IsoThread(
            ISO_DIAMETER,
            ISO_PITCH,
            length,
            external=external,
            end_finishes=ends,
            manufacturing_compensation=allowance,
        )
    return MetricTrapezoidalThread(
        f"{TR_DIAMETER:g}x{TR_PITCH:g}",
        length,
        external=external,
        end_finishes=ends,
        manufacturing_compensation=allowance,
    )


def hex_prism(across_flats: float, height: float):
    """Hexagonal prism on z=0, flats facing +Y and -Y."""
    return extrude(RegularPolygon(across_flats / 2, 6, major_radius=False), amount=height)


def bolt_x() -> float:
    return 0.0


def nut_x(index: int) -> float:
    return (index + 1) * NUT_PITCH


def bolt(size: str):
    """Hex head on the bed and the thread above it, at nominal size (no allowance)."""
    y, head_af, _ = SIZES[size]
    ext = thread(size, BOLT_THREAD_LENGTH, True, 0.0, ("square", "chamfer"))
    core_r = ext.root_radius - ext.interference / 2
    body = hex_prism(head_af, HEAD_HEIGHT)
    body += Pos(0, 0, HEAD_HEIGHT - CORE_EMBED) * Cylinder(
        core_r, BOLT_THREAD_LENGTH + CORE_EMBED, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )
    body = body.fuse(*(Pos(0, 0, HEAD_HEIGHT) * ext).solids()).clean()
    return Pos(bolt_x(), y, 0) * body


def label(clearance: float) -> str:
    return f"{clearance:.2f}"


def nut(size: str, index: int):
    """Hex nut with the pair's whole clearance, a lead-in at both mouths and a labelled tab."""
    y, _, nut_af = SIZES[size]
    clearance = CLEARANCES[index]
    inn = thread(size, NUT_HEIGHT, False, clearance, ("fade", "fade"))
    bore_r = inn.root_radius + clearance + inn.interference / 2
    body = hex_prism(nut_af, NUT_HEIGHT)
    body += Pos(0, -nut_af / 2 - TAB_LENGTH / 2 + 0.5, 0) * Box(
        TAB_WIDTH, TAB_LENGTH + 1.0, TAB_THICKNESS, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )
    body -= Pos(0, 0, NUT_HEIGHT / 2) * Cylinder(bore_r, NUT_HEIGHT + 2)
    body = body.fuse(*inn.solids()).clean()
    # Lead-in: a 45 degree cone at each mouth, from the thread's major diameter outwards.
    # Each cone starts 1 mm outside the face (no coplanar cut) and ends at the major diameter.
    mouth_r = inn.root_radius + clearance
    wide_r = mouth_r + LEAD_CHAMFER + 1.0
    centred = (Align.CENTER, Align.CENTER, Align.MIN)
    body -= Pos(0, 0, -1.0) * Cone(wide_r, mouth_r, LEAD_CHAMFER + 1.0, align=centred)
    body -= Pos(0, 0, NUT_HEIGHT - LEAD_CHAMFER) * Cone(
        mouth_r, wide_r, LEAD_CHAMFER + 1.0, align=centred
    )
    body += raised_text(
        label(clearance), LABEL_SIZE, LABEL_HEIGHT, 0, -nut_af / 2 - TAB_LENGTH / 2, TAB_THICKNESS
    )
    return Pos(nut_x(index), y, 0) * body


def build():
    """Returns the print layout without exporting; tests call it directly."""
    parts = []
    for size in SIZES:
        parts.append(bolt(size))
        parts += [nut(size, i) for i in range(NUT_COUNT)]
    return Compound(parts)


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
