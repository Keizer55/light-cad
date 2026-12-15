# Calibration: hole gauge

> A plate with nine vertical holes and a wall with nine horizontal holes, Ø2 to Ø10 mm, each
> column labelled with its nominal diameter, to measure how much the printer closes a hole.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-11-04; waiting to be printed |
| **Design** | AI (Claude + build123d) |
| **Script** | [`holes.py`](holes.py) |

Harness of the [`fit-calibration`](../../docs/probes/fit-calibration.md) probe, phase 2 of the
[roadmap](../../docs/roadmap.md): it gives the number behind `HOLE_OVERSIZE` in
`light_cad/tolerances.py` (a textbook 0.3 mm today), separately for vertical and horizontal holes.
[`calibration-fit`](../calibration-fit/README.md) already covered the 1.0 to 2.0 mm range
(printed 2026-11-01); this one covers 2 to 10 mm, the sizes of screws, bearings and pins.

## Specification

### Function

Measure the printed diameter of every hole with the calliper. The holes are modelled **at the
nominal diameter, with no oversize**: the gap between nominal and printed is the result. Each
column has one nominal; the same number is cut twice, vertically in the plate (the front row,
marked `V`) and horizontally through the wall behind (the back row, marked `H`), so the two
orientations are compared at the same size.

### Critical measures

The hole diameters are the experiment; the printed value of each is the result. Rows below show
the ends of the scale (Ø2 to Ø10 in steps of 1); every hole is asserted one by one in
[`tests/test_calibration_holes.py`](../../tests/test_calibration_holes.py).

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Smallest vertical hole | 2 | ± 0.001 | First point of the vertical-hole curve |
| Largest vertical hole | 10 | ± 0.001 | Last point of the vertical-hole curve |
| Smallest horizontal hole | 2 | ± 0.001 | First point of the horizontal-hole curve |
| Largest horizontal hole | 10 | ± 0.001 | Last point; its top overhangs, so it may droop |
| Plate thickness | 4 | ± 0.001 | Length of the vertical holes (same as `calibration-fit`) |
| Wall thickness | 4 | ± 0.001 | Length of the horizontal holes |
| Material between neighbouring holes | 3 | ± 0.001 | Wider than `MIN_WALL`, so no hole depends on how thin walls print |

Hole diameters: 2, 3, 4, 5, 6, 7, 8, 9, 10 mm. Overall size 91 × 24 × 17.6 mm.

### Print

| | |
| --- | --- |
| **Material** | PLA first; PETG needs its own pass (see the probe) |
| **Orientation** | as modelled: plate flat on the bed, the wall standing up at the back |
| **Supports** | none. The horizontal holes bridge their own top, so the larger ones droop a little: that droop is part of what is measured (measure each hole across and up-down) |
| **Settings** | the profile recorded in [`docs/printer.md`](../../docs/printer.md), unchanged between prints |
| **Bed** | 91 × 24 mm in a 256 × 256 mm bed |
| **Plastic** | model volume 11 cm³ (13.7 g of PLA if it were solid); less with sparse infill |

#### Slicer settings

Proposed on `2026-12-06` and confirmed by the user. [`print.json`](print.json) holds the
override for `scripts/slice.py`; all other settings stay on the base profile in
[`docs/printer.md`](../../docs/printer.md).

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| `enable_support` | `0` | Base `process.json` has `enable_support=1`; horizontal holes must bridge unsupported because droop is part of what the gauge measures | `/print-setup 2026-12-06`, user |
| `brim_type` | `no_brim` | Base profile; keeps bed-side hole edges clean | `docs/printer.md` |
| `layer_height` | `0.20` | Matches `LAYER_HEIGHT` in `light_cad/tolerances.py` | `docs/printer.md` |
| `wall_loops` | `4` | Calibrates with the real base profile (`slow - 0.20mm Standard @BBL A1`) | `docs/printer.md` |
| `sparse_infill_density` / `pattern` | `15%` / `alignedrectilinear` | Unchanged base profile | `docs/printer.md` |
| `elefant_foot_compensation` | `0.075` | Keep constant across all 3 calibration prints | `docs/printer.md` |
| `xy_hole_compensation` / `xy_contour_compensation` | `0` / `0` | Stay 0 so the probe measures raw printer shrinkage | `docs/printer.md` |

### How to measure

For the larger holes, take two readings at 90° with the calliper's inside jaws and write their
mean. The inside jaws do not measure the smallest holes (about Ø2 and Ø3) reliably: measure
those with drill-bit shanks or gauge pins and write the largest one that passes. Record the
method used for each hole (calliper, bit or pin) next to its value in the probe's results. For a horizontal hole the two readings
are across (X) and up-down (Z); write both, because the up-down one is the one that droops.
Printed minus nominal is the number for `HOLE_OVERSIZE`; the probe has the decision rule.

## Geometry choices

- **Same pitch for both rows.** One label per column serves the vertical hole in front and the
  horizontal one behind it.
- **3 mm between hole edges.** Wider than the 1.2 mm `MIN_WALL`, so the walls between holes are
  not part of what this gauge tests.
- **Plate and wall 4 mm.** The same length as `calibration-fit`'s holes, so both gauges grip the
  same way. Thicker would use more plastic without changing the diameter.
- **Wall holes share one centre height** (10 mm above the bed) so the wall is only 17 mm tall;
  the Ø10 hole leaves 2 mm of material above it.
- **Labels are plain numbers** (the nominal in mm), bold, 4.5 mm font and 0.6 mm raised (3 layers).
  Bold gives a stroke of about 0.7 mm, wider than one 0.4 mm line. They stand on the plate, not
  inside a hole, so they do not alter any measured edge.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Hole gauge 2 to 10 mm, vertical and horizontal, labelled, no supports | Label font first 4 mm; raised to 4.5 mm after zooming the render | |
