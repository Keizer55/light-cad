---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: fit-calibration
title: Real clearances and holes of my printer
question: >-
  What clearance per side gives a press fit, a sliding fit and a loose fit, and how much does a
  vertical hole need to be oversized, with my printer and usual material?
status: por-medir
started: 2026-10-23
decided:
verdict: abierto
evidence:
headline:
harness: projects/calibration-holes/ · projects/calibration-clearance/ · projects/calibration-walls/
run: python projects/calibration-holes/holes.py; python projects/calibration-clearance/clearance.py; python projects/calibration-walls/walls.py
raw: artifacts/probes/fit-calibration/   # photos and measurements; ignored by git
experiments: [LC-E02]
---

# Real clearances and holes of my printer

> Phase 2 of the [roadmap](../roadmap.md). Its results replace the starting values in
> `light_cad/tolerances.py`; every value changed cites this probe.
>
> This document is the criterion and the results sheet. **There is no measurement yet of the
> test pieces below**: all three are modelled (2026-11-04) and waiting to be printed.

## Question

`light_cad/tolerances.py` has textbook values for a typical FDM printer with a 0.4 mm nozzle. Without
the values of this printer, a fit that fails does not say whether the design or the machine failed.

## What the result would decide

Written on 2026-11-04, **before printing the test pieces**. The first two points and the variation
rule come from the 2026-10-23 version; the concrete values, the by-hand scale and the minimum-wall
rules are set now.

A data point from `calibration-fit` already existed on 2026-11-01 (see [below](#previous-data-point-2026-11-01))
and was known when this was written: it was used to choose the 0.10 to 0.50 range, not to decide
anything.

### Test pieces

| Test piece | What it has | What is measured |
| --- | --- | --- |
| [`calibration-holes`](../../projects/calibration-holes/README.md) | 9 vertical and 9 horizontal holes, Ø2 to Ø10 in steps of 1, modelled at their nominal (no `HOLE_OVERSIZE`), labelled `2` to `10` | Printed diameter of each one |
| [`calibration-clearance`](../../projects/calibration-clearance/README.md) | 9 loose pins with a Ø6.00 shaft and a 6 mm plate with 9 through sockets of Ø6.20, 6.30 … 7.00 (clearance per side 0.10, 0.15 … 0.50), labelled `0.10` to `0.50` | Fit of each pair by hand; shaft and socket with calipers |
| [`calibration-walls`](../../projects/calibration-walls/README.md) | 9 walls 6 mm tall and 9 ribs with 0.6 mm of relief, from 0.4 to 2.0 in steps of 0.2, labelled `0.4` to `2.0` | Printed thickness and whether they come out whole |

`calibration-fit` (holes from 1.0 to 2.0 mm for the wheel axle) is another piece, already printed,
and is not part of this test piece.

### How each fit is judged by hand

Each pin is tried in **its own** socket (the label on the head matches the one on the plate), with
the plate resting on the table. Four possible results, in this order:

| Result | What you feel |
| --- | --- |
| **does not go in** | With the thumb, pushing and twisting, the shaft does not go down until the head touches the plate |
| **press** | It goes all the way in only by pushing hard (thumb or the palm of the hand). When released it does not move, and pulling it out takes clear effort on the head |
| **sliding** | It goes in and out pushing with the fingertips, with continuous friction felt along the travel. It does not fall by its own weight when left at the mouth of the socket |
| **loose** | No noticeable friction: placed at the mouth of the socket and released, it falls on its own until the head touches the plate, and lateral play is felt when moving it |

So as not to depend on the mood of the day: the nine pairs are tried one after another and in order
of clearance, and the sequence has to be monotonic (does not go in → press → sliding → loose, with
no going back). A pair that breaks the order is noted and repeated by hand before the result is
accepted. If it keeps breaking it, the measurement of that print does not count and another one is
printed.

### How it is measured with calipers

- **Insertion direction**: each pin goes in **tip first, through the top face** of the plate (the
  one opposite the bed) and comes out through the mouth on the bed side. The tip of the pin and that
  mouth have a 0.4 mm chamfer (`LEAD_CHAMFER`) so that the elephant's foot of the first layers does
  not decide the fit. Shaft and socket are measured **at mid height, away from the chamfers**.
- **Pin shaft**: outside jaws, at mid height of the shaft (4 mm above the tip), two readings at 90°
  and the mean is noted, to 0.01 mm.
- **Socket**: inside jaws (or a gauge pin if you have one), at mid height of the hole, two readings
  at 90°, mean to 0.01 mm.
- **Real clearance per side** = (socket − shaft) / 2.
- **Holes of `calibration-holes`**: inside jaws, two readings at 90°, mean, for the large ones. The
  inside jaws of the calipers **do not measure the smallest holes reliably (roughly Ø2 and Ø3)**:
  those are measured with the drill-bit index or with calibrated pins, taking **the largest one that
  passes** (the printed diameter lies between that one and the next one that does not pass). **The
  method used for each hole is noted** (calipers, drill bit or pin, and the value) in the results
  sheet; the mean in rule 3 mixes methods, and that is why which was which is written down. On a
  horizontal hole the two readings are one **across the width** (X) and one **top to bottom** (Z):
  they are noted separately, because the top-to-bottom one is the one that sinks when printing as
  an overhang.
- **Walls and ribs**: outside jaws at mid length, two readings 3 mm apart, mean. Also note whether
  the wall or rib came out whole, hollow, split or partial.
- **Elephant's foot compensation** in Bambu Studio: its value is noted before printing and kept the
  same in the 3 prints (also in `docs/printer.md`). Changing it between prints would change exactly
  what the chamfers of the clearance test piece measure.
- Everything is done with the piece at room temperature, at least one hour after printing it.

### Decision rules

They are applied once the **3 prints** of each test piece are done, not before.

1. **Variation.** For each caliper measurement (shaft diameter, socket diameter, hole diameter, wall
   thickness), if the maximum and the minimum of the 3 prints differ by **more than 0.1 mm** →
   nothing is decided: first the printer is calibrated (flow, extrusion, temperature) and the prints
   are repeated. `tolerances.py` is not touched.
2. **Clearances.** Each one becomes the **smallest** clearance per side of the test piece that gives
   that fit in **3 of 3** prints:
   - `CLEARANCE_PRESS`: the smallest with a *press* result in all 3.
   - `CLEARANCE_SLIDE`: the smallest with a *sliding* result in all 3.
   - `CLEARANCE_LOOSE`: the smallest with a *loose* result in all 3.
   If the fit changes from one print to another at the same clearance, that clearance is not valid
   and the next one is looked at. If no pair gives a fit (the first is already *sliding*, or the
   last is still not *loose*), the range of the test piece falls short: it is widened and repeated,
   not extrapolated.
   The values are the **modelled** ones (0.10, 0.15 …), which are the ones that will go in
   `tolerances.py`; the real clearance measured with calipers does not replace that value, it serves
   to check the order (it must grow with the label; a pair that deviates more than 0.05 from its
   neighbour is repeated) and to explain a result.
3. **Holes.** `HOLE_OVERSIZE` becomes the mean of (nominal − measured) over the **vertical holes**
   of `calibration-holes` (all 9, in the 3 prints), rounded to 0.05 mm. If the mean of the
   **horizontal** ones (with the across-the-width reading) differs from that of the vertical ones
   by more than 0.1 mm, a separate value is added for them. If the top-to-bottom reading of the
   horizontal ones differs from the across-the-width one by more than 0.1 mm, it is noted as a
   design rule (large horizontal holes come out oval) and is not corrected with a number.
   The holes of `calibration-fit` (Ø1 to Ø2) **are not part** of that mean: they are another test
   piece and another range of sizes.
4. **Minimum wall and detail.**
   - `MIN_FEATURE` becomes the **width of the thinnest rib that comes out whole** along its 10 mm
     and with a thickness measured within ±0.1 mm of the nominal **in the 3 prints, plus a 0.2 mm
     step of margin**.
   - `MIN_WALL` is a design margin (3 perimeters), not the printer's limit: **it only changes
     upwards**, if the 1.2 mm wall does not come out whole and within ±0.1 mm of the nominal in all
     3. If the 1.2 one comes out well, it stays at 1.2.
5. **Rounding and citation.** Every new value is rounded to 0.05 mm, and in its comment in
   `tolerances.py` this probe, the date and the material are cited. If something could not be
   decided, the value stays as it was.
6. **One material per run.** The calibration is valid for one material and one profile. The **first
   run is with PLA** and is written as such in `tolerances.py`. **PETG needs its own run** (another
   3 prints of each test piece, another results sheet below): its numbers are not deduced from the
   PLA ones, and they are not mixed into the same values of `tolerances.py` while the file has a
   single column per constant.
7. **How the clearance is applied when designing.** The sockets of `calibration-clearance` are
   modelled at `pin + 2 × clearance` **without** `HOLE_OVERSIZE`, so the measured clearances already
   include what the printer closes a vertical round hole by. **Pending a decision with the
   numbers**: whether, when designing a socket, only `CLEARANCE_*` is used (and `HOLE_OVERSIZE` is
   left for screw and axle holes), or both. Whatever is decided goes into `docs/decisions.md` and
   into the comment in `tolerances.py`; until then they are not added together.

### Closing test of phase 2

The roadmap's closing criterion asks for **a pin and a socket designed with `CLEARANCE_SLIDE`, and
an M3 hole with `SCREW_CLEARANCE_HOLE["M3"]`**, that fit the first time with the usual material.
That verification piece **is not made and comes after updating `tolerances.py`**: it is designed
with the new values, with its specification before the code, and printed only once. Making it now
would test the textbook values, which is exactly what this test piece replaces. Phase 2 is not
closed until that piece is printed and fits.

## Setup

| | |
| --- | --- |
| **Data** | `calibration-holes` (Ø2 to Ø10, vertical and horizontal), `calibration-clearance` (9 pairs, 0.10 to 0.50 mm per side in steps of 0.05) and `calibration-walls` (0.4 to 2.0 mm), 3 prints of each |
| **Machine** | Bambu Lab A1, 0.4 mm nozzle. The profile, the slicer version, the plate and the filament, **unconfirmed** in [`docs/printer.md`](../printer.md): they are noted before the first print and do not change between the 3 |
| **Versions** | build123d 0.13.0; slicer and version, in `docs/printer.md` |
| **Alternatives** | Each clearance step of the pin and socket; each hole diameter; each wall thickness |

### What to print

The three test pieces fit together on a 256 × 256 mm plate (142 × 36, 91 × 24 and 87 × 36 mm). One
print = the three test pieces in the **same job**, so that they share temperature, flow and
cooling. It is repeated 3 times, in three different jobs (preferably on different days or starts,
so that the repetition also counts). The order of the models on the plate does not matter, but it
is kept constant. Pins and socket plate go in the same job, always.

## Metrics

Diameters measured with calipers (mean of 2 measurements at 90°) and type of fit observed per pair
(does not go in · press · sliding · loose), according to the tables above. Any decision is taken
on these metrics, not on a print that looks good.

## Results

One sheet per material. **Empty: there is no measurement yet.** The date of each print and the
commit of the pieces are noted in the print log of each test piece's README.

### PLA (first run)

Material and profile: ❓ (note brand and colour, Bambu Studio profile and version).

#### Fit of each pair (by hand)

Each cell: does not go in · press · sliding · loose.

| Clearance per side (mm) | Print 1 | Print 2 | Print 3 | Same in all 3? |
| --- | --- | --- | --- | --- |
| 0.10 | | | | |
| 0.15 | | | | |
| 0.20 | | | | |
| 0.25 | | | | |
| 0.30 | | | | |
| 0.35 | | | | |
| 0.40 | | | | |
| 0.45 | | | | |
| 0.50 | | | | |

#### Caliper measurements of the pairs (mm)

| Modelled clearance | Shaft 1 | Socket 1 | Shaft 2 | Socket 2 | Shaft 3 | Socket 3 | Real clearance per side (mean) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.10 | | | | | | | |
| 0.15 | | | | | | | |
| 0.20 | | | | | | | |
| 0.25 | | | | | | | |
| 0.30 | | | | | | | |
| 0.35 | | | | | | | |
| 0.40 | | | | | | | |
| 0.45 | | | | | | | |
| 0.50 | | | | | | | |

Maximum − minimum variation between the 3 prints (rule 1): shaft ____ · socket ____ mm.

Bambu Studio elephant's foot compensation used in the 3 prints: ____ (unconfirmed; no default
value is assumed).

#### Holes (mm)

| Nominal | Method (calipers · drill bit · pin) | Vertical 1 | Vertical 2 | Vertical 3 | Vertical closing (nominal − mean) | Horizontal, width (mean of 3) | Horizontal, top to bottom (mean of 3) | Horizontal closing (nominal − width) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | | | | | | | | |
| 3 | | | | | | | | |
| 4 | | | | | | | | |
| 5 | | | | | | | | |
| 6 | | | | | | | | |
| 7 | | | | | | | | |
| 8 | | | | | | | | |
| 9 | | | | | | | | |
| 10 | | | | | | | | |
| **Mean** | | | | | | | | |

#### Walls and ribs (mm)

| Nominal | Wall measured (mean of 3) | Whole in all 3? | Rib measured (mean of 3) | Whole in all 3? |
| --- | --- | --- | --- | --- |
| 0.4 | | | | |
| 0.6 | | | | |
| 0.8 | | | | |
| 1.0 | | | | |
| 1.2 | | | | |
| 1.4 | | | | |
| 1.6 | | | | |
| 1.8 | | | | |
| 2.0 | | | | |

### PETG (second run, separate)

Not started. Everything above is repeated with PETG on an identical sheet, with its own 3 prints.
Until then, no value in `tolerances.py` is valid for PETG.

### Previous data point (2026-11-01)

A data point from `calibration-fit`, printed and measured before the criterion above was written,
with material and profile not noted. **It is not a decision and does not enter the means above.**

| Piece | What was measured |
| --- | --- |
| `calibration-fit`, 11 holes from Ø1.0 to Ø2.0 | A 1.4 mm axle fitted best in the hole modelled at 1.7 mm. That amounts to the printer closing that hole by about 0.3 mm. A toy-car wheel (kept out of this repo) uses 1.7 mm because of this |

## Decision (YYYY-MM-DD)

<Pending: filled in by applying the rules above once there are the 3 prints of each test piece
with PLA. Value by value: `CLEARANCE_PRESS`, `CLEARANCE_SLIDE`, `CLEARANCE_LOOSE`,
`HOLE_OVERSIZE` (and the horizontal one if applicable), `MIN_FEATURE`, `MIN_WALL`.>

## Limits

- Valid for one material and one profile. **PLA first; PETG needs its own run**; any other
  material (TPU, ABS) too.
- Only round holes and pins from Ø2 to Ø10 with a vertical axis (and horizontal holes without a
  pin). A fit with the pin lying down, with non-round shapes or with another pin size is not tested.
- A by-hand fit clearance is a judgement; the scale above bounds it, but does not turn it into a
  force measurement.
- A single material in the comment of each constant in `tolerances.py` while the file has no
  columns per material.
- The closing test of phase 2 (pin with `CLEARANCE_SLIDE` and M3 hole) comes after this decision
  and is not part of it.
