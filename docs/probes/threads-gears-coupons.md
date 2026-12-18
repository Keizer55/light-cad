---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: threads-gears-coupons
title: Thread clearance and gear backlash of my printer
question: >-
  What radial clearance does a printed M10×1.5 or Tr12×3 nut need to run by hand on a printed bolt,
  and what backlash does a printed 20/30 module 1.5 spur pair need to turn without binding?
status: por-medir               # por-medir | en-curso | medido | descartado
started: 2026-12-17
decided:
verdict: abierto                # adoptar | condicional | descartar | abierto
evidence:                       # A measured · B observed · C criterion
headline: >-
  Not printed yet
harness: projects/calibration-thread/thread.py, projects/calibration-gear/gear.py
run: python projects\calibration-thread\thread.py ; python projects\calibration-gear\gear.py
raw: artifacts/probes/threads-gears-coupons/   # ignored by git
experiments: []
---

# Thread clearance and gear backlash of my printer

> Comes from the "Threads and gears" section of the [roadmap](../roadmap.md). It gives the first
> real values for a `THREAD_CLEARANCE` and a `GEAR_BACKLASH` in `light_cad/tolerances.py`, which the
> `threads-gears` skill still calls "guess". Same method as [`fit-calibration`](fit-calibration.md).
> The coupons are [`calibration-thread`](../../projects/calibration-thread/README.md) and
> [`calibration-gear`](../../projects/calibration-gear/README.md); the library is chosen in
> [`threads-gears-library`](threads-gears-library.md).

## Question

The skill proposes a clearance and a backlash from general FDM practice. Whether they work on this
printer, with this material and profile, is only known by printing. Until then nothing in
`light_cad/tolerances.py` can change (principle 2 of the [roadmap](../roadmap.md)).

## What the result would decide

Written on 2026-12-17, **before anything is printed**. The thresholds are choices, not measurements.

Conditions of a valid run: PLA (PETG needs its own run), the profile of
[`docs/printer.md`](../printer.md) unchanged, the layer height in each coupon's README (0.12 mm for
the threads, 0.20 mm for the gears), the ten thread bodies in one job and the seven gear parts in
another, one print of each, repeated as under "Order and repeats". A print is **discarded** and redone if, with calipers:

- the printed M10 or Tr12 bolt has a crest diameter more than 0.3 mm from the modelled one (the
  printer is far off, so clearance is not the first problem; record it and see `print-issue`), or
- the printed centre distance of the gear plate is not 37.50 ± 0.05 mm, or a pin holes does not
  take a 5 mm steel pin by hand and leave it without rocking.

### Threads, per profile (M10 and Tr12 separately)

Hand test on every nut, both directions, fingers only, nut on its own bolt:

| Class | What it feels like |
| --- | --- |
| **Binds** | Stops before the end of the 30 mm thread, or needs a tool or the palm |
| **Tight** | Turns end to end with a noticeable, even resistance, no tool |
| **Runs** | Turns end to end with little resistance and no stop, and does not rock on the bolt by more than the thread's own play |
| **Loose** | Runs, and rocks visibly or slides along the bolt by more than 0.5 mm when pushed |

- **`THREAD_CLEARANCE` for a profile** = the smallest pair clearance of its four nuts that is
  **Runs in every valid print**, provided it is not **Loose** in any. It is the radial clearance of the
  pair; a part with two printed halves splits it evenly between them. Flank clearance is that value
  times tan(half the thread angle), written next to it.
- If the smallest nut already **Runs** in every valid print → the value is only an upper bound. Nothing
  enters `tolerances.py`; a second coupon with smaller steps comes first.
- If even the largest nut **Binds** or is **Tight** in any print → nothing enters; a second coupon
  with larger steps comes first, and the measured bolt and nut sizes are checked for a printing
  error (pitch, crest diameter) before blaming the clearance.
- If a nut **Runs** in two prints and is **Tight** or **Binds** in the third → it does not count,
  and the spread is reported as the repeatability of the printer for this thread.
- Measured, whatever the result, with calipers: bolt crest diameter, nut bore at the crests, and
  the distance across 10 crests of the bolt (pitch). The difference from the model is what the
  printer adds, and goes into the results table next to each class.

### Gears (one pair set)

Hand test on every pair, on the two steel pins, the pinion held by its rim and the wheel turned,
then the other way round, 3 pinion turns (2 wheel turns) each way, so every tooth meets every other
that it can:

| Class | What it feels like |
| --- | --- |
| **Binds** | Stops, or skips a tooth, at any point of the 3 turns |
| **Tight** | Turns throughout with a noticeable tight spot or evident friction |
| **Runs** | Turns throughout with even, light resistance, no stop, no skip |
| **Loose** | Runs, and the wheel rocks more than the largest modelled backlash (0.426 mm at the pitch circle) when the pinion is held |

- **`GEAR_BACKLASH`** = the smallest pair backlash of the three, along the line of action as asked of
  `py_gearworks`, that **Runs in every valid print** and is not **Loose** in any. The play it really has at the
  pitch circle is measured and written next to it (rocking travel of a mark on the wheel's rim,
  times pitch radius over rim radius).
- Same outcomes as for threads when the smallest pair already runs (an upper bound only), when even
  the largest does not (bigger steps first), or when one print disagrees with the other two.
- Measured, whatever the result: span over 3 teeth of the pinion and over 4 of the wheel for every
  pair (modelled 11.441 · 11.366 · 11.291 and 16.079 · 16.004 · 15.929 mm), and the printed gear
  bore. The difference between modelled and measured span is the tooth thinning the printer adds.

### Order and repeats

Merged on 2026-12-17 from a parallel draft of this probe (`thread-gear-fit`, by a cloud session on
2026-12-16) whose coupons were M8×1.25 and Tr10×2 with printed pins; this probe keeps the
approved M10×1.5 / Tr12×3 coupons and the steel pins, and takes its rules below.

- **Monotonic order.** The nuts of a profile, tried from the smallest clearance up, must go
  Binds → Tight → Runs → Loose and never back; same for the three gear pairs. A nut or pair that
  breaks the order is tried again, and if it keeps breaking it, that print does not count.
- **Repeats.** After one valid print a value enters `light_cad/tolerances.py` with verdict
  *condicional*; a second print of the same coupon giving the same step makes it *adoptar*. A
  second print that disagrees by one step is settled by a third, by majority. (This replaces
  "3 prints of each" above as the minimum before anything is written: 3 prints are only needed
  when the first two disagree.)
- **Two profiles.** If the first Running nuts of M10 and Tr12 are the same step or neighbouring
  steps in *flank* clearance, one value (the larger); two or more steps apart, one value per
  profile.

### What enters the repo

A value goes into `light_cad/tolerances.py` only with its row in the results table of this probe
cited in the comment (`THREAD_CLEARANCE_ISO`, `THREAD_CLEARANCE_TRAPEZOID`, `GEAR_BACKLASH`), and the
skill's "guess" for it is replaced by the value and this probe. Every value is for PLA at the layer
height of the coupon; another material or layer height keeps the old "guess" until it is run.

## Setup

| | |
| --- | --- |
| **Data** | 10 thread bodies (2 bolts, 8 nuts) and 7 gear parts (6 gears, 1 plate), 1 to 3 prints of each plate |
| **Machine** | Bambu Lab A1, 0.4 mm nozzle, Textured PEI, Bambu Studio 2.9.2.62 ([`docs/printer.md`](../printer.md)) |
| **Versions** | `build123d` 0.13.0, `bd_warehouse` 0.4.0, `py_gearworks` 0.0.25, `light_cad` at the commit of each print |
| **Alternatives** | Clearance of 4 nuts per thread profile, backlash of 3 pairs |

## Metrics

Hand-test class per nut and per pair, per print; the caliper numbers listed above; and the commit,
material and slicer settings of each print, in the "Prints" table of each coupon's README.

## Results

Not printed yet. When it is, one table per coupon: one row per nut or pair, one column per print
with its class, then the measured numbers.

## What it says

Not measured yet.

## Hypotheses

- Radial clearance is the wrong number to compare across profiles: what binds a thread is the gap
  on its flanks, which is the radial value times tan(half angle). What would refute it: the
  M10 and Tr12 nuts that first **Run** having the same *radial* clearance rather than a similar
  *flank* one.
- At 0.12 mm layers the threads need less clearance than at 0.20 mm. What would refute it: the same
  coupon printed at 0.20 mm giving the same first running nut.

## Decision

Pending the prints.

**What would reopen it:** another material, another layer height, a nozzle change, or a fit that
fails in a real part after the value is adopted.

## How to repeat

```powershell
.\.venv\Scripts\python.exe projects\calibration-thread\thread.py
.\.venv\Scripts\python.exe projects\calibration-gear\gear.py
.\.venv\Scripts\python.exe scripts\plate.py calibration-thread --open
.\.venv\Scripts\python.exe scripts\plate.py calibration-gear --open
```

The geometry is deterministic (no seed). The raw outputs go to
`artifacts/probes/threads-gears-coupons/<YYYYMMDD_HHMMSS>/`.

## Limits

- Hand feel is a judgement. The classes are fixed in advance, but two people could split them
  differently; the same person does all three prints.
- One size per thread profile, one module, 3 backlash values, PLA, no load. A result is not a value
  for a different size, a metal shaft with a different fit, or a gear that carries torque.
- A steel pin is part of the gear test: a different shaft changes the backlash.
