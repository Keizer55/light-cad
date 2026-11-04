# Calibration: axle-hole sizes

> A small plate with eleven through holes from Ø1.0 to Ø2.0 mm, to find the hole diameter that
> the printer needs for the 1.4 mm axle of the [Lotus 11 wheel](../lotus11-rear-wheel/README.md).

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-11-01; waiting to be printed |
| **Design** | AI (Claude + build123d) |
| **Script** | [`fit.py`](fit.py) |

Harness of the [`fit-calibration`](../../docs/probes/fit-calibration.md) probe, first slice: only
vertical holes, only the axle. The wheel's first print did not fit the axle, and one number
(`BORE_SHRINK`, how much the printer closes a hole) was a guess.

## Specification

### Function

Try the real 1.4 mm axle in every hole, and measure each hole with the calliper (or a drill
bit / pin gauge if there is one). The plate is 4 mm thick, the same length as the wheel's axle
hole, so the grip is the same.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Hole diameters (modelled) | 1.0, 1.1 … 2.0 | ± 0.001 | They are the experiment: the printed value of each is the result |
| Thickness | 4.0 | ± 0.2 | Same length as the wheel's axle hole |
| Hole pitch | 5.0 | ± 0.2 | Walls between holes stay ≥ 3 mm |

The smallest hole (Ø1.0) is at the end with the cut corner.

### Print

| | |
| --- | --- |
| **Material** | the one the wheel will use (see [`docs/printer.md`](../../docs/printer.md)) |
| **Orientation** | flat, holes vertical: the same direction as the wheel's axle hole when its axis is vertical |
| **Supports** | none |
| **Settings** | the wheel's: same layer height and walls, so the hole is made the same way |

## Reading the result

For each hole write the printed diameter and how the axle behaves: *does not enter*, *tight
(has to be pushed, holds)*, *holds by friction*, *loose*. Then:

- the hole to put in the wheel is the one where the axle is **tight and holds**; its modelled
  diameter is the new value of `BORE_DIAMETER` in `lotus11-rear-wheel/part.py`;
- printed minus modelled, over all holes, is the real `BORE_SHRINK` (and a candidate for
  `HOLE_OVERSIZE` in `common/tolerances.py`, only through the probe).

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| 2026-11-01 | | ❓ | Axle Ø1.4 fits best in the 4th largest hole (modelled Ø1.7) | Printer closes holes by ≈ 0.3 mm; wheel bore set to Ø1.7 |

## AI iterations

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | A small piece with holes of several sizes to find the right tolerance | | 1 |
