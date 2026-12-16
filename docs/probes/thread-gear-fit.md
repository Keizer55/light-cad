---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: thread-gear-fit
title: Thread clearance and gear backlash on my printer
question: >-
  Which radial clearance lets a printed thread pair run by hand without wobble, and which backlash
  lets a printed gear pair turn freely, on the A1 with PLA?
status: por-medir
started: 2026-12-16
decided:
verdict: abierto
evidence:
headline: >-
  (pending: the coupons are modelled, not printed)
harness: projects/calibration-thread/thread.py · projects/calibration-gear/gear.py
run: python scripts/plate.py calibration-thread --open · python scripts/plate.py calibration-gear --open
raw: the parts' READMEs (Prints table) and the results sheet below
experiments: []
---

# Thread clearance and gear backlash on my printer

> It comes from the [roadmap](../roadmap.md) section "Threads and gears". The `threads-gears` skill
> uses a guess (0.20 mm for both) until this probe gives `THREAD_CLEARANCE` and `GEAR_BACKLASH` for
> `light_cad/tolerances.py`.

## Question

`bd_warehouse` and `py_gearworks` draw exact threads and gears with whatever clearance or backlash
they are given ([`threads-gears-library`](threads-gears-library.md)), but the right value depends
on how this printer closes small gaps. A printed nut that binds or wobbles, or gears that jam, say
nothing about the design unless the value was measured.

## What the result would decide

Written on 2026-12-16, **before printing the coupons**.

### Coupons

| Coupon | What it has | What is tried |
| --- | --- | --- |
| [`calibration-thread`](../../projects/calibration-thread/README.md) | Nominal M8×1.25 and Tr10×2 bolts; 4 nuts per size with 0.10, 0.20, 0.30, 0.40 mm radial clearance (all on the nut), labelled on a tab | Each nut on its own size's bolt, by hand |
| [`calibration-gear`](../../projects/calibration-gear/README.md) | Plate with 3 pin pairs at 37.5 mm; 3 pairs of module 1.5 gears (20 + 30 teeth) with 0.10, 0.20, 0.30 mm backlash, labelled | Each pair on its own pins, by hand |

Both: PLA, as modelled (thread and gear axes vertical), each coupon in one job; threads at 0.12 mm
layers, gears at 0.20 mm, and the slicer settings recorded in each coupon's README.

### How each nut is judged

Hold the bolt by its head, start the nut on the tip with the chamfered mouth first, and turn it
with the fingers only. Four results, in this order:

| Result | What you feel |
| --- | --- |
| **does not go on** | It does not start, or it stops before its top face passes the end of the thread |
| **tight** | It runs the full length only with a firm grip or a tool, or catches at some point |
| **good** | It runs the full length with the fingers, smooth, and at mid-length rocking it gives no clear wobble |
| **loose** | It runs freely and rocking it at mid-length gives clear wobble (it tilts or clicks) |

The four nuts of a size are tried in order of clearance and the sequence has to be monotonic
(does not go on → tight → good → loose, never back). A nut that breaks the order is tried again;
if it keeps breaking it, that print does not count.

### How each gear pair is judged

Put the pair on its pins (the pinion on the pin under its label), hold the plate flat, and turn
the pinion with one finger. Three results, in this order:

| Result | What you feel |
| --- | --- |
| **binds** | The wheel does not complete 3 full revolutions in each direction, or it catches at some point |
| **good** | 3 full revolutions each way, smooth, and holding the pinion still the wheel rocks only a little |
| **loose** | It turns freely but holding the pinion still the wheel rocks clearly, or the teeth jump when the gears are pushed lightly apart |

Same monotonic rule over the three pairs (binds → good → loose).

### Calipers (to interpret, not to decide)

M8 and Tr10 bolt major diameters at mid-length, pin diameters on the plate, and gear bores, each
once, written in the results sheet.

### Decision rules

- **Thread**: `THREAD_CLEARANCE` (radial clearance of a printed pair, PLA, axis vertical) = the
  smallest clearance rated **good**, per profile. If ISO and Tr give the same step or neighbouring
  steps, one value (the larger); if they are two or more steps apart, one value per profile.
- **Gear**: `GEAR_BACKLASH` (backlash of a printed pair on printed pins, PLA) = the smallest
  backlash rated **good**.
- If every nut of a size, or every gear pair, is on the tight side (does not go on / tight /
  binds) → no value; the next coupon covers the range above (threads 0.40–0.70, gears 0.30–0.60).
  If the smallest value is already **loose** → no value; the next coupon covers the range below.
- **Repeats**: after one print a value enters `light_cad/tolerances.py` with verdict
  *condicional*; a second print of the same coupon that gives the same step turns it into
  *adoptar*. A second print that disagrees by one step → a third print decides by majority.
- The `threads-gears` skill then reads `THREAD_CLEARANCE` and `GEAR_BACKLASH` from
  `light_cad/tolerances.py`, citing this probe, instead of its guesses.

## Setup

| | |
| --- | --- |
| **Data** | The two coupons above, printed on the Bambu Lab A1 ([`docs/printer.md`](../printer.md)) |
| **Machine** | Bambu Lab A1, 0.4 mm nozzle, Textured PEI |
| **Versions** | `bd_warehouse` 0.4.0, `py_gearworks` 0.0.25, `build123d` 0.13.0 |
| **Alternatives** | 4 thread clearances per profile; 3 gear backlashes |

## Results

(pending)

| Print | Date | Profile | 0.10 | 0.20 | 0.30 | 0.40 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | | M8 | | | | |
| 1 | | Tr10 | | | | |
| 1 | | Gears | | | | — |

## Limits

- PLA only; PETG needs its own pass, as in [`fit-calibration`](fit-calibration.md).
- Printed pins add slop: the gear value is an upper bound for gears on tighter or metal shafts.
- One engaged length (8 mm) and one module (1.5): other sizes inherit the value as a starting
  point, not as a measurement.
