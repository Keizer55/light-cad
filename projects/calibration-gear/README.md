# Calibration: printed gear backlash

> Three spur gear pairs, each with a different backlash, and one plate that holds any of them at
> the same centre distance, to find the backlash at which printed gears turn without binding or
> skipping on this printer.

| | |
| --- | --- |
| **Status** | 🚧 specification approved by the user on 2026-12-17 and modelled the same day; waiting to be printed. **One approved item is not modelled: see the bottom-edge relief** |
| **Design** | AI (Claude + build123d + `py_gearworks`) |
| **Script** | [`gear.py`](gear.py) |

## Specification

### Function

A plate with two shafts 37.5 mm apart. Mount a pair (20 and 30 teeth), turn the wheel a full
revolution each way and write whether it runs freely, has tight spots, binds or skips, and how much
it rocks with the other gear held. Then swap in the next pair on the same shafts. The result is
what a future `GEAR_BACKLASH` in `light_cad/tolerances.py` will come from.

### Proposal

Backlash values are for the **pair, along the line of action**, which is what `py_gearworks` takes.
The play at the pitch circle is that divided by cos 20°. Each gear of a pair gets half.

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| Module | 1.5 mm | Smallest the skill recommends for a printed gear that carries anything; the size the library probe verified | `threads-gears` skill (guess) · probe `threads-gears-library` |
| Teeth | 20 and 30 | Both above 17 (no undercut at 20°), 3:2 ratio, small plate | guess |
| Pressure angle | 20° | Standard | `threads-gears` skill |
| Face width | 9 mm | 6 × module, the low end of the usual range | guess |
| Backlash steps, 3 pairs | 0.10 · 0.25 · 0.40 mm (0.106 · 0.266 · 0.426 at the pitch circle) | Expected tight, about right and loose. Steps of 0.15 put 0.075 mm between neighbouring pairs on each gear, which calipers can still tell apart | guess |
| How it is varied | three matched pairs, both gears of a pair thinned equally; centre distance fixed | It is how a real part will use the value. Changing the centre distance instead would mix in the plate's accuracy | criterion |
| Shafts | two 5 mm steel pins (the plain shank of a 5 mm drill bit works) | **Printed posts would spoil the test**: 0.2 mm of radial play on each shaft moves the backlash by up to 0.29 mm, about the whole range being measured | criterion |
| Gear bore | `hole_diameter(5.0)` = 5.30 mm modelled | Should print at about 5.0 and turn on the pin with little play | `light_cad/tolerances.py` (`HOLE_OVERSIZE`, uncalibrated) |
| Plate | about 90 × 58 × 8 mm, two Ø5.30 pin holes 37.5 mm apart, a Ø9 × 0.6 mm boss under each gear | Holds the pins square; the bosses keep the gear faces off the plate | guess |
| Bottom edge of the teeth | **not modelled** (approved as a 0.4 mm relief at 45°) | Elephant foot on the first layers could decide the backlash. A tapered extrude of the involute profile fails in OCCT (2D offset), and a rim-only chamfer would not touch the flanks that mesh. The slicer's elephant-foot compensation (0.075 mm in the base profile) applies to every outline, flanks included, and stays constant across the 3 prints | guess |
| Labels | pair backlash embossed on the top face of both gears of the pair | Six loose gears must not get mixed up | criterion |
| Orientation | gears flat, axes vertical; plate flat | The involute is traced in XY | `threads-gears` skill |
| Layer height | 0.20 mm, the base profile | The tooth form is in XY, so layer height matters much less than for the threads | `docs/printer.md` |
| Supports | none | All prismatic | guess, checked with `print_facts.py` after modelling |

The trade-off that matters most is the shafts: steel pins make the backlash readable but need two
5 mm pins or drill bits. With printed posts the coupon is self-contained, but it would only say
whether a pair turns, and could not set `GEAR_BACKLASH`.

### Critical measures

Nominal model values. The tolerance is for the model (asserted in the test). The span is measured
with the outside jaws across 3 teeth (20T) or 4 teeth (30T), and is what shows each gear's tooth
thinning directly: it drops by that gear's share of the backlash.

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Centre distance between pin holes | 37.50 | ± 0.02 | 1.5 × (20 + 30) / 2; every 0.1 mm of error is 0.073 mm of backlash |
| Outside diameter, 20T | 33.0 | ± 0.05 | module × (teeth + 2) |
| Outside diameter, 30T | 48.0 | ± 0.05 | Same |
| Span over 3 teeth, 20T, pairs 0.10 · 0.25 · 0.40 | 11.441 · 11.366 · 11.291 | ± 0.02 | 11.491 at zero backlash, minus half the pair's backlash |
| Span over 4 teeth, 30T, pairs 0.10 · 0.25 · 0.40 | 16.079 · 16.004 · 15.929 | ± 0.02 | 16.129 at zero backlash, minus half the pair's backlash |
| Face width | 9.0 | ± 0.05 | Both gears of a pair overlap fully |
| Gear bore | 5.30 | ± 0.02 | Play on the pin adds to the backlash |
| Pin holes in the plate | 5.30 | ± 0.02 | Same |
| Interference of each pair at 37.5 mm | < 0.01 mm³ | | The model itself must not bind |

The spans are from the standard formula for base tangent length. The test measures the tooth
thickness on the solids and checks the spans from it, and checks the pair backlash at the pitch
circle.

Harness of the probe [`threads-gears-coupons`](../../docs/probes/threads-gears-coupons.md), whose
criterion was written before printing. Asserted in
[`tests/test_calibration_gear.py`](../../tests/test_calibration_gear.py).

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| Gear bore on a 5 mm steel pin | close running | `HOLE_OVERSIZE` through `hole_diameter()` |
| Pin in the plate | snug, pushed in by hand | `HOLE_OVERSIZE` through `hole_diameter()` |
| The two gears of a pair | mesh | none yet: the backlash steps are guesses, and this coupon exists to measure them |

### Printing

| | |
| --- | --- |
| **Material** | PLA first; PETG needs its own run |
| **Orientation** | everything flat, gear axes vertical |
| **Supports** | none |
| **Maximum size** | the 6 gears and the plate fit on one A1 plate (256 × 256 mm) |

#### Slicer settings

The supports and layer height were in the proposal the user approved on 2026-12-17.
[`print.json`](print.json) holds the one override for `scripts/slice.py`; everything else stays on
the base profile in [`docs/printer.md`](../../docs/printer.md), with elephant-foot compensation
unchanged between prints (see the relief row above).

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| `enable_support` | `0` | Everything is prismatic and prints flat | `threads-gears` skill 2026-12-17 · user |
| `layer_height` | `0.20` | The base profile; the tooth form is in XY | `docs/printer.md` · user |

## Skill log (2026-12-17)

- **Already given by the user (2026-12-16), so not asked**: a printed gear pair on a plate, at 2–3
  backlash values.
- **Print it at all?** Yes: the point of the part is to measure printed gears, hand-turned, no load.
- **Asked**: approval of the table above, in particular the backlash steps and whether two 5 mm
  steel pins or drill bits are available for the shafts.
- **User's changes**: none. Approved as proposed on 2026-12-17. Deviation from the approved table, found while modelling: the bottom-edge relief could not be built (see the table).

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
| 1 | Model the approved spec: plate, 6 gears, labels, test of every critical measure | The 0.4 mm 45° bottom relief on the teeth could not be built: a tapered extrude of the involute profile fails (OCCT 2D offset). Left out and documented instead of shipping a rim-only chamfer that would not touch the flanks | |
