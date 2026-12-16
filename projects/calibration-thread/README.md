# Calibration: thread clearance

> One bolt and four nuts per thread size (ISO M8×1.25 and trapezoidal Tr10×2), each nut with a
> radial clearance from 0.10 to 0.40 mm, to find which clearance a printed thread pair needs.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-12-16; waiting to be printed |
| **Design** | AI (Claude + build123d + `bd_warehouse`, through the `threads-gears` skill) |
| **Script** | [`thread.py`](thread.py) |

Harness of the [`thread-gear-fit`](../../docs/probes/thread-gear-fit.md) probe, from the roadmap
section "Threads and gears" ([roadmap](../../docs/roadmap.md)). It gives the thread clearance that
the `threads-gears` skill uses instead of a guess.

## Specification

Proposed with the `threads-gears` skill and approved by the user on 2026-12-16 (sizes: one coarse
ISO and one trapezoidal; 3–4 clearances; no metal parts available; PLA).

### Function

Two bolts (M8×1.25 and Tr10×2) at their **nominal** size, and four nuts per size. Each nut carries
the **whole radial clearance of the pair** (`manufacturing_compensation` of `bd_warehouse`), so a
nut tests exactly one value against a bolt that never changes. The value is raised on a tab on the
side of the nut (`0.10` to `0.40`); the two sizes cannot be mixed up by eye. Each nut is screwed
onto **its own size's** bolt by hand, from the bolt tip.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| M8 bolt major diameter | 8.00 | ± 0.02 | Nominal: only the nut changes |
| Tr10 bolt major diameter | 10.00 | ± 0.02 | Same |
| Bolt threaded length | 15 | ± 0.001 | Longer than the nut, so the nut can run its full height and past |
| Radial clearance of the first nut | 0.10 | ± 0.001 | Added to the nut's crest radius (minor diameter + 2 × clearance) |
| Radial clearance of the last nut | 0.40 | ± 0.001 | Same, last nut |
| Clearance step | 0.10 | ± 0.001 | Between neighbouring nuts |
| Nut height (engaged length) | 8 | ± 0.001 | 6.4 turns of M8, 4 turns of Tr10×2: enough to feel binding or wobble |
| Lead-in chamfer | 0.6 | ± 0.001 | 45° at both nut mouths and a chamfered end on each bolt tip, so the first turn catches |

The crest of each nut and the bolt diameters are asserted in
[`tests/test_calibration_thread.py`](../../tests/test_calibration_thread.py), with a check that
the tightest nut (0.10) screws onto its bolt with no interference in the model.

### Fits

| With what | Type | Clearance |
| --- | --- | --- |
| Each nut on its bolt | to be found | 0.10 / 0.20 / 0.30 / 0.40 mm radial, all on the nut (guess range) |

### Printing

| | |
| --- | --- |
| **Material** | PLA (user, 2026-12-16) |
| **Orientation** | as modelled: bolts standing on their heads, nuts flat with the tab on the bed (thread axis vertical) |
| **Supports** | none |
| **Bed** | 129 × 65 mm in a 256 × 256 mm bed |

All ten parts in **the same job**. The approved proposal asks for **0.12 mm layers** (a round
thread profile at pitch 1.25); run `print-setup` (`/print-setup calibration-thread`) to record it in
`print.json` before slicing.

#### Slicer settings

To be proposed with `print-setup`.

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| | | | |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## Print issues

| Date | Print | Symptom | Measured | Cause (a–d) | Fix tried | Result |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | pending |

## AI iterations

Log for the probe `docs/probes/ai-cad-workflow.md`.

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | `threads-gears` skill (2026-12-16): proposed M8×1.25 + Tr10×2, nominal bolts, 4 nuts at 0.10–0.40, tab labels, axis vertical, PLA at 0.12 mm; asked about metal parts. The user answered: no metal parts, PLA | Nothing: approved as proposed | 2 |
