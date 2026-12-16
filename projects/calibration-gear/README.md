# Calibration: gear backlash

> Three spur gear pairs (module 1.5, 20 and 30 teeth) with a backlash of 0.10, 0.20 and 0.30 mm,
> turned by hand on printed pins, to find which backlash a printed pair needs.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-12-16; waiting to be printed |
| **Design** | AI (Claude + build123d + `py_gearworks`, through the `threads-gears` skill) |
| **Script** | [`gear.py`](gear.py) |

Harness of the [`thread-gear-fit`](../../docs/probes/thread-gear-fit.md) probe, from the roadmap
section "Threads and gears" ([roadmap](../../docs/roadmap.md)). It gives the gear backlash that the
`threads-gears` skill uses instead of a guess.

## Specification

Proposed with the `threads-gears` skill and approved by the user on 2026-12-16 (2–3 backlash
values; printed pins are fine, no metal parts; PLA).

### Function

A plate with six printed pins, two per pair at the theoretical centre distance, and six loose
gears. Every pair is the same except its backlash, which `py_gearworks` gets by thinning the teeth
(the centre distance stays 37.5 mm). The value is raised on both gears of a pair and on the plate
next to its pins. Each pair is turned by hand on its own pins.

The pins and bores add their own slop, the same for the three pairs: the pairs compare among
themselves, and the absolute value found is an upper bound for gears on tighter shafts.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Module | 1.5 | — | Same as the library probe; the `threads-gears` floor for gears that carry anything |
| Teeth (pinion / wheel) | 20 / 30 | — | Over 17: no undercut at 20° |
| Pressure angle | 20° | — | Standard |
| Face width | 6 | ± 0.001 | 4 × module |
| Centre distance (pins) | 37.50 | ± 0.001 | Theoretical: m × (20 + 30) / 2 |
| Backlash of each pair | 0.10 / 0.20 / 0.30 | ± 0.005 | Along the line of action; measured on the model in the test |
| Pin diameter | 5.0 | ± 0.001 | Printed, vertical |
| Gear bore | 6.1 | ± 0.001 | `hole_diameter(5 + 2 × CLEARANCE_LOOSE)`: a printed bore of 5.8 around the pin |
| Collar under each gear | Ø8 × 1 | ± 0.001 | Keeps the gear off the plate |
| Bore chamfer (bed side) | 0.4 | ± 0.001 | Against elephant foot in the bore |

Asserted in [`tests/test_calibration_gear.py`](../../tests/test_calibration_gear.py), including the
backlash of each modelled pair (rotating the wheel each way until it touches) and no interference.

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| Gear bore on its pin | loose | `CLEARANCE_LOOSE` (0.4 per side) + `HOLE_OVERSIZE` |
| Pinion with wheel | to be found | 0.10 / 0.20 / 0.30 mm backlash (guess range) |

### Printing

| | |
| --- | --- |
| **Material** | PLA (user, 2026-12-16) |
| **Orientation** | as modelled: plate flat with the pins up, gears flat (axis vertical) with the bore chamfer on the bed |
| **Supports** | none |
| **Bed** | 177 × 164 mm in a 256 × 256 mm bed |

Plate and gears in **the same job**, 0.20 mm layers (module 1.5 needs no finer). The profile's
elephant-foot compensation stays as recorded in [`docs/printer.md`](../../docs/printer.md): the
bottom edge of the teeth touches the mesh.

#### Slicer settings

To be proposed with `print-setup` (`/print-setup calibration-gear`).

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
| 1 | `threads-gears` skill (2026-12-16): proposed module 1.5, 20 + 30 teeth, 3 pairs at 0.10–0.30 backlash, printed pins Ø5 at 37.5 with a loose bore, labels, flat, PLA at 0.20 mm; asked about metal pins. The user answered: printed pins are fine, PLA | Nothing: approved as proposed | 2 |
