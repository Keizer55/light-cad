# Lamp fit sample

> A short slice of each side of the press-fit joint of
> [`lamp-truncated-triangle`](../lamp-truncated-triangle/README.md), printed first to check with
> the real printer that the lip enters the next block with the intended clearance.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-10-30; waiting to be printed and measured |
| **Design** | AI (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Why it exists

The lamp's three blocks join with a thin lip that enters the neighbouring block with
`CLEARANCE_PRESS` = 0.1 mm per side, a textbook value that has never been printed on this
printer. Finding out with the full lamp costs hours of printing to test a tenth of a millimetre.
This sample is two rings a few centimetres tall with the **same plan, wall, lip and clearance**
as the lamp: `part.py` builds them with the lamp's own `ring()` and `lip()`, so whatever is
measured here is what the lamp will print. The full plan is kept on purpose: the warping of a
110 mm ring is part of what the fit depends on.

What it answers: does the lip go in by hand, does it hold, and how much clearance did the
printer actually leave. The answer feeds the lamp's README and the
[`fit-calibration`](../../docs/probes/fit-calibration.md) probe.

## Specification

### Function

Two pieces that fit into each other like the lamp's bottom and middle blocks:

- **plug**: the top edge of the bottom block. A ring of wall, `PLUG_HEIGHT` tall, with the lip
  sticking up `LIP_HEIGHT` above it.
- **socket**: the bottom edge of the middle block. A plain ring of wall, `SOCKET_HEIGHT` tall,
  that slides down over the lip.

Everything except the two heights is read from the lamp's `part.py` (`LONG_SIDE`, `CORNER_CUT`,
`WALL`, `LIP_WALL`, `LIP_HEIGHT`, `LIP_ANCHOR`, `CLEARANCE_PRESS`) and is not repeated here.

### Critical dimensions

The plan is a hexagon with alternating 110 and 30 mm sides, so there are no two parallel long
faces: a caliper measures from a **long face to the short cut face opposite it**. Those two are
what to measure on the printed parts.

| Dimension | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Socket inner width, long face to opposite cut face | 117.24 | measured, not set | What the lip has to enter |
| Lip outer width, long face to opposite cut face | 117.04 | measured, not set | What enters the socket |
| Clearance per side = (socket inner − lip outer) / 2 | 0.10 | the value under test | `CLEARANCE_PRESS`; a press fit by hand, no tools |
| Lip thickness | 1.2 | | `LIP_WALL` = `MIN_WALL`, 3 perimeters |
| Lip protrusion above the plug | 8 | | `LIP_HEIGHT`; how deep the socket seats |
| Wall | 2 | | `WALL`, same as the lamp |
| Outer plan, long face to opposite cut face | 121.24 | | Same plan as the lamp (110 / 30 sides) |

The model values come from the geometry: inscribed radius 49.07 to a long face, 72.17 to a cut
face, so 121.24 outside, 121.24 − 2 × 2 = 117.24 inside the socket and 121.24 − 2 × 2.1 = 117.04
outside the lip. `tests/test_lamp_fit_sample.py` checks them with `common/measure.py`.

### Fits

| With what | Type | Clearance (`common/tolerances.py`) |
| --- | --- | --- |
| Plug lip inside the socket | Press fit (the lamp's joint) | `CLEARANCE_PRESS` (0.1 per side) |

### Printing

| | |
| --- | --- |
| **Material** | Plug: the lamp's opaque PLA. Socket: the lamp's **translucent PLA**, because the fit depends on the material of each side |
| **Orientation** | Both upright, as modelled: plug with the lip up, socket as a plain ring |
| **Supports** | None. The lip's anchor ring leaves a 1.3 mm ledge overhanging inwards at 7 mm height, the same one the lamp's bottom block has; it is part of what the sample tests |
| **Max size** | 140 × 121 × 23 mm (plug) and 140 × 121 × 15 mm (socket): fit the Bambu Lab A1 bed (256 mm) |
| **Material use** | Plug ≈ 20 cm³, socket ≈ 12 cm³ (model volumes; the slicer says the time) |

## What to measure after printing

1. **Does the lip go in by hand?** Expected: firm hand pressure, no tools, all the way down to
   the plug's edge.
2. **Does it hold?** Lift the socket: the plug should come with it and not wobble.
3. **With the caliper**, on each of the three long faces: socket inner width and lip outer width
   (long face to opposite cut face), and the lip thickness. Real clearance per side =
   (socket inner − lip outer) / 2.
4. Write the result in the table below and, in the lamp's README, whether the joint is kept as
   it is or `CLEARANCE_PRESS` needs a different value for this printer (that change goes through
   the `fit-calibration` probe, per `CLAUDE.md`).

If it does not fit by a little, note by how much: that number is the calibration.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

Log for the `docs/probes/ai-cad-workflow.md` probe. One row per time the script had to be fixed.

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Fit sample from the lamp's joint, reusing its `ring()` and `lip()` | Built and passed the tests on the first try; not printed yet | |
