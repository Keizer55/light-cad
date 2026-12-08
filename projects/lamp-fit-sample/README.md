# Lamp fit sample

> A short slice of each side of the press-fit joint of
> [`lamp-truncated-triangle`](../lamp-truncated-triangle/README.md), printed first to check with
> the real printer that the tube enters the opaque block with the intended clearance.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-10-30; waiting to be printed and measured |
| **Design** | AI (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Why it exists

The lamp's translucent tube goes inside a thin skirt of the bottom and top blocks with
`CLEARANCE_PRESS` = 0.1 mm per side, a textbook value that has never been printed on this
printer. Finding out with the full lamp costs hours of printing to test a tenth of a millimetre.
This sample is two rings a few centimetres tall with the **same plan, tube, skirt, seat and
clearance** as the lamp: `part.py` builds them with the lamp's own `ring()` and `tube_seat()`, so whatever is
measured here is what the lamp will print. The full plan is kept on purpose: the warping of a
110 mm ring is part of what the fit depends on.

What it answers: does the tube go in by hand, does it hold, and how much clearance did the
printer actually leave. The answer feeds the lamp's README and the
[`fit-calibration`](../../docs/probes/fit-calibration.md) probe.

## Specification

### Function

Two pieces that fit into each other like the lamp's bottom and middle blocks (joint of
2026-12-08):

- **plug**: the end of the middle tube. A plain ring, `PLUG_HEIGHT` tall.
- **socket**: the top edge of the bottom block. Wall, skirt `JOINT_DEPTH` deep and the seat the tube
  rests on.

Everything except the two heights is read from the lamp's `part.py` (`LONG_SIDE`, `CORNER_CUT`,
`WALL`, `SKIRT`, `JOINT_DEPTH`, `LEDGE_FLAT`, `CLEARANCE_PRESS`) and is not repeated here.

### Critical dimensions

The plan is a hexagon with alternating 110 and 30 mm sides, so there are no two parallel long
faces: a caliper measures from a **long face to the short cut face opposite it**.

| Dimension | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Socket inner width, long face to opposite cut face | 118.84 | measured, not set | What the tube has to enter |
| Tube outer width, long face to opposite cut face | 118.64 | measured, not set | What enters the socket |
| Clearance per side = (socket inner − tube outer) / 2 | 0.10 | the value under test | `CLEARANCE_PRESS`; a press fit by hand, no tools |
| Skirt thickness | 1.2 | | `SKIRT` = `MIN_WALL`, 3 perimeters |
| Joint depth | 8 | | `JOINT_DEPTH`; how deep the tube seats |
| Tube wall | 2 | | `WALL`, same as the lamp |
| Outer plan, long face to opposite cut face | 121.24 | | Same plan as the lamp (110 / 30 sides) |

121.24 − 2 × 1.2 = 118.84 inside the skirt and 121.24 − 2 × 1.3 = 118.64 outside the tube.
`tests/test_lamp_fit_sample.py` checks them with `common/measure.py`.

### Fits

| With what | Type | Clearance (`common/tolerances.py`) |
| --- | --- | --- |
| Tube inside the socket skirt | Press fit (the lamp's joint) | `CLEARANCE_PRESS` (0.1 per side) |

### Printing

| | |
| --- | --- |
| **Material** | Plug: the lamp's **translucent PLA**. Socket: the lamp's opaque PLA, because the fit depends on the material of each side |
| **Orientation** | Both upright, as modelled |
| **Supports** | None expected: the seat has a 45° underside |
| **Max size** | 140 × 121 × 15 mm: fits the Bambu Lab A1 bed (256 mm) |

## What to measure after printing

1. **Does the tube go in by hand?** Expected: firm hand pressure, no tools, all the way down to
   the seat.
2. **Does it hold?** Lift the tube: the socket should come with it and not wobble.
3. **With the caliper**, on each of the three long faces: socket inner width and tube outer width
   (long face to opposite cut face), and the skirt thickness. Real clearance per side =
   (socket inner − tube outer) / 2. Also look at it against a light.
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
| 2 | New joint of the lamp: plain tube inside a skirt | The lips would have shown behind the translucent wall | |
