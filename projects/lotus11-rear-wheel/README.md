# Lotus 11 rear wheel (N19 O-rings, 1.4 mm axle)

> The rear wheel of the [Lotus 11 CyberBrick](https://makerworld.com/en/models/2448823-lotus-11-cyberbrick),
> remade a bit bigger for the O-rings I have and with a tighter axle hole.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-10-31; waiting to be printed and measured |
| **Design** | AI (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Origin

Based on `rear_left_wheel.stl` from the MakerWorld model (not copied into this repo: it is
someone else's file). The wheel is a body of revolution, so `part.py` rebuilds its section instead
of editing the mesh. Left and right wheels are the same part (the section is a
body of revolution), so one print per side.

The original, measured from the STL: Ø27 × 15.5 mm, three O-ring grooves with the bottom at Ø23.0
and a 1.5 mm arc radius (a ~3 mm ring), a conical pocket on the `z = 0` face, a ring boss in the
pocket on the other face, and a 4 mm long axle hole made of a Ø2.0 relief circle with three
lobes at Ø1.7 that grip the axle.

## Changes from the original

| | Original | Here | Why |
| --- | --- | --- | --- |
| Groove bottom | Ø23.0 | **Ø24.6** | The N19 ring (24.6 × 3.6) sits unstretched |
| Groove arc | r = 1.5 | r ≈ 1.8, opening 3.2 mm | 3.6 mm ring; the original also squeezed the ring 0.2 mm per side |
| Ridge between grooves | Ø27.0 | **Ø28.8** | Keeps the ridge just above the ring's centre line (ring centre at Ø28.2) |
| Groove pitch | 5.55 mm | 5.45 mm | Room for the wider grooves inside the same 15.5 mm width |
| Axle hole | Three lobes at Ø1.7 in a Ø2.0 relief circle | **Plain round hole, Ø1.7** modelled | Axle is 1.4 mm; the lobes stand 0.35 mm proud and a 0.4 mm nozzle merges them into a triangle (seen on the first print) |

Everything else (pockets, boss, chamfers, width 15.5 mm) is copied from the original.

## Specification

### Function

Press-fits on a 1.4 mm axle by its round axle hole, and carries three O-rings as
tyres. It turns inside the Lotus 11 chassis, so its envelope matters.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Axle (the part it must grip) | 1.4 | measured, ± 0.05 | Calliper, by the user, 2026-10-31 |
| Axle hole, modelled | Ø1.7 | ± 0.001 | The size that fitted best on the [`calibration-fit`](../calibration-fit/README.md) plate (2026-11-01, 4th largest of Ø1.0–2.0) |
| Axle hole, printed | ≈ Ø1.4 | ± 0.1 | The printer closes the hole by 0.3 mm, so it comes out the axle size: the grip |
| Groove bottom | Ø24.6 | ± 0.2 | The ring seats on it, unstretched |
| Groove opening (between ridge flanks) | 3.2 | ± 0.15 | Ring squeezed 0.2 per side |
| Ridge | Ø28.8 | ± 0.2 | Ring protrudes beyond it |
| Width | 15.5 | ± 0.2 | Fixed by the chassis |
| Ring on the wheel | Ø31.8 outer | — | **Check it clears the chassis** (the original ring gave ~Ø29–30) |

The hole is measured, not guessed: on the calibration plate the Ø1.7 hole held the axle best, so
`BORE_SHRINK` = 0.3 mm (the same as `HOLE_OVERSIZE` in `common/tolerances.py`, which is only a
manual value until the `fit-calibration` probe closes). Printed with the plate's settings and
material; keep them for the wheel.

### Fits

| With | Type | Clearance |
| --- | --- | --- |
| Axle Ø1.4 | press (round hole) | 0 (printed ≈ axle); chosen on `calibration-fit`, not from `common/tolerances.py` |
| N19 O-ring 24.6 × 3.6 | seated, unstretched, squeezed 0.2 per side | `RING_SQUEEZE` |

### Print

| | |
| --- | --- |
| **Material** | see [`docs/printer.md`](../../docs/printer.md) |
| **Orientation** | ❓ not decided; the conical pocket on `z = 0` needs supports facing the bed or a side print |
| **Supports** | ❓ to decide on the first print |
| **Maximum size** | Ø28.8 × 15.5, far inside the build volume |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

First print: one wheel only. Try the axle and put a ring on. If the axle still slips, raise
`BORE_INTERFERENCE` (0 → 0.05); if it will not go in, lower it.

## AI iterations

Log for the `ai-cad-workflow` probe.

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Bigger wheel for N19 rings and a tighter axle hole, from the MakerWorld STL | The profile was reconstructed from slices of the STL; a first script had a zero-length segment between ridge and groove | 2 (two answers: axle and hole diameters) |
| 2 | The print came out as a triangle and the wheel did not fit | The three 0.35 mm lobes are below what a 0.4 mm nozzle resolves: replaced by a plain round hole. Fit problem still open (see Critical measures) | 1 |
