# Calibration: printed thread clearance

> Two bolts (M10×1.5 and Tr12×3) and four nuts for each, every nut with a different clearance, to
> find the clearance at which a printed nut runs by hand on a printed bolt on this printer.

| | |
| --- | --- |
| **Status** | 🚧 specification approved by the user on 2026-12-17 and modelled the same day; waiting to be printed |
| **Design** | AI (Claude + build123d + `bd_warehouse`) |
| **Script** | [`thread.py`](thread.py) |

## Specification

### Function

One bolt per thread profile, printed head down, and four nuts that only differ in clearance. Try
each nut on its bolt by hand, from one end to the other, and write which ones bind, which run and
which rattle. The result is what a future `THREAD_CLEARANCE` in `light_cad/tolerances.py` will come
from, one value per profile.

### Proposal

"Clearance" below is the **radial clearance of the pair**: the bolt's compensation plus the nut's.
Both bolts are compensated 0.10 mm, the skill's starting value for one printed part, and each nut
takes the rest.

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| Coarse ISO size | M10×1.5 | Coarse pitch, above the M6 floor for a printed ISO thread, comfortable to turn by hand | size class: user 2026-12-16 · the size: guess |
| Trapezoidal size | Tr12×3 | ISO 2904 size. 3 mm pitch is easy for a 0.4 mm nozzle and the nut fits the same body as the M10 one | size class: user 2026-12-16 · the size: guess |
| ISO clearances, 4 nuts | 0.10 · 0.20 · 0.30 · 0.40 mm radial | Expected to go from binding to rattling. 0.058 · 0.115 · 0.173 · 0.231 mm per flank | guess |
| Trapezoidal clearances, 4 nuts | 0.20 · 0.35 · 0.50 · 0.65 mm radial | Wider than ISO on purpose: at a 15° flank the same radial value gives less than half the flank gap. These give 0.054 · 0.094 · 0.134 · 0.174 mm per flank | guess |
| Bolt compensation | 0.10 mm radial, both bolts | Splits the clearance between the two printed parts | guess (`threads-gears` skill: `CLEARANCE_SLIDE / 2`) |
| Threaded length of bolt | 30 mm | Long enough that a pitch error shows as binding half way | guess |
| Nut height | 10 mm (M10) · 12 mm (Tr) | 6.7 and 4 turns engaged | guess |
| Nut body and bolt head | hex, 22 mm across flats; head 6 mm high | One size for all, turnable by fingers, over 3 mm of wall around the largest thread | guess |
| Ends | faded thread ends, 45° lead-in chamfer on bolt tips and on both mouths of each nut (0.8 mm ISO, 1.5 mm Tr) | The first turn starts cleanly, and elephant foot does not close the bed-side mouth | guess |
| Labels | pair clearance embossed on one face of each nut; `M10` or `Tr12` on each head | Loose nuts must not get mixed up | criterion |
| Orientation | every thread axis vertical: bolts head down, nuts flat | A horizontal thread prints oval | `threads-gears` skill |
| Layer height | 0.12 mm for the whole plate | The base profile is 0.20 mm, which gives only 7.5 layers per turn on the M10. **The clearances found will be valid for 0.12 mm** | guess |
| Supports | none | 60° and 30° threads with a vertical axis stay within the overhang limit | guess, checked with `print_facts.py` after modelling |

The trade-off that matters most is the layer height: at 0.12 mm the threads should come out better
and the plate takes longer, but every real threaded part will then have to be printed at 0.12 mm
for the calibrated value to apply.

Harness of the probe [`threads-gears-coupons`](../../docs/probes/threads-gears-coupons.md), whose
criterion was written before printing. The ten bodies are asserted one by one in
[`tests/test_calibration_thread.py`](../../tests/test_calibration_thread.py), thread volumes included.

### Critical measures

Nominal model values. The tolerance is for the model (asserted in the test); what the printer does
to them is the result of the coupon.

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| M10 bolt, diameter over the crests | 9.80 | ± 0.02 | 10 − 2 × 0.10. Caliper-accessible: says how much the printer adds to an external thread |
| M10 nuts, bore at the crests | 8.38 · 8.58 · 8.78 · 8.98 | ± 0.02 | For clearances 0.10 to 0.40. Caliper-accessible with the inside jaws |
| Tr12 bolt, diameter over the crests | 11.80 | ± 0.02 | 12 − 2 × 0.10 |
| Tr12 nuts, bore at the crests | 9.20 · 9.50 · 9.80 · 10.10 | ± 0.02 | For clearances 0.20 to 0.65 |
| Pitch, M10 (bolt and nuts) | 1.500 | ± 0.005 | Compensation must be radial only; a changed pitch binds after a few turns |
| Pitch, Tr12 (bolt and nuts) | 3.000 | ± 0.005 | Same |
| Threaded length, both bolts | 30 | ± 0.1 | "Runs the full length" is measured over this |
| Nut height | 10 (M10) · 12 (Tr12) | ± 0.05 | Turns engaged, so the four nuts feel comparable |
| Volume of each bolt and nut | pinned in the test from the first verified build | ± 1 % | A failed thread boolean leaves a valid solid without its thread |

The thread roots are 0.1 mm deeper than nominal between flanks (the bore and the core sit inside
the library's interference band). That is extra root clearance and is not a critical measure.

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| Each nut with its profile's bolt | threaded, turned by hand | none yet: the clearances above are guesses, and this coupon exists to measure them |

### Printing

| | |
| --- | --- |
| **Material** | PLA first; PETG needs its own run |
| **Orientation** | bolts standing on their heads, nuts flat, all thread axes vertical |
| **Supports** | none |
| **Maximum size** | the 10 bodies fit on one A1 plate (256 × 256 mm) |

#### Slicer settings

The two values below were in the proposal the user approved on 2026-12-17. [`print.json`](print.json)
holds them for `scripts/slice.py`; everything else stays on the base profile in
[`docs/printer.md`](../../docs/printer.md). `/print-setup calibration-thread` can still refine the rest.

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| `layer_height` | `0.12` | 7.5 layers per M10 turn at 0.20 mm is too coarse; the clearances found are valid for 0.12 mm | `threads-gears` skill 2026-12-17 · user |
| `enable_support` | `0` | Vertical thread axes keep both profiles within the overhang limit | `threads-gears` skill 2026-12-17 · user |

## Skill log (2026-12-17)

- **Already given by the user (2026-12-16), so not asked**: one coarse ISO size and one trapezoidal
  size, a bolt and nuts at 3–4 clearances, printed on printed.
- **Print it at all?** Yes: the point of the part is to measure a printed thread. No insert.
- **Asked**: approval of the table above, in particular the two sizes, the clearance steps and the
  0.12 mm layer height.
- **User's changes**: none. Approved as proposed on 2026-12-17.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## Print issues

| Date | Print | Symptom | Measured | Cause (a–d) | Fix tried | Result |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | pending |

## AI iterations

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Model the approved spec: 2 bolts and 8 nuts, labels, lead-in chamfers, test of every critical measure | The first draft of the tests measured across the axis line (it also reports the far side) and the contiguous thickness across a bore; both were test mistakes, fixed. The model needed no change | |
