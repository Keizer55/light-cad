# Calibration: thinnest wall and raised detail

> A strip with nine free-standing walls and nine raised ribs, 0.4 to 2.0 mm thick, each column
> labelled, to see what the printer really makes at the small end.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-11-04; waiting to be printed |
| **Design** | AI (Claude + build123d) |
| **Script** | [`walls.py`](walls.py) |

Harness of the [`fit-calibration`](../../docs/probes/fit-calibration.md) probe, phase 2 of the
[roadmap](../../docs/roadmap.md). It checks `MIN_WALL` (1.2 mm) and `MIN_FEATURE` (0.8 mm) of
`light_cad/tolerances.py` against the printer: which walls come out solid, and how thick they
actually are.

## Specification

### Function

Nine columns, from 0.4 to 2.0 mm in steps of 0.2. Each column has:

- a **wall** standing 6 mm above the base, 10 mm long (back row);
- a **rib** raised 0.6 mm on the base, 10 mm long (front row);
- the **label** with the nominal thickness in mm, between the two rows.

Walls and ribs are different tests: a wall is perimeters going up through many layers, a rib is
a few layers on top of the base.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Thinnest wall | 0.4 | ± 0.001 | One nozzle line: the printer's lower limit |
| Thickest wall | 2.0 | ± 0.001 | Top of the scale |
| Thinnest rib | 0.4 | ± 0.001 | Same, for a raised detail |
| Thickest rib | 2.0 | ± 0.001 | Same, top of the scale |
| Base thickness | 1.2 | ± 0.001 | 6 layers: stiff enough to hold, little plastic |
| Wall height above the base | 6 | ± 0.001 | Tall enough to feel a thin wall bend |
| Rib height above the base | 0.6 | ± 0.001 | 3 layers of 0.2 mm |

Thicknesses: 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0 mm (asserted one by one in
[`tests/test_calibration_walls.py`](../../tests/test_calibration_walls.py)). Overall size
87 × 35.5 × 7.2 mm.

### Print

| | |
| --- | --- |
| **Material** | PLA first; PETG needs its own pass (see the probe) |
| **Orientation** | as modelled: base flat, walls standing up |
| **Supports** | none |
| **Settings** | the profile recorded in [`docs/printer.md`](../../docs/printer.md), unchanged between prints |
| **Bed** | 87 × 36 mm in a 256 × 256 mm bed |
| **Plastic** | model volume 4.4 cm³ (5.5 g of PLA if it were solid); less with sparse infill |

#### Slicer settings

Proposed on `2026-12-06` and confirmed by the user. [`print.json`](print.json) holds the
override for `scripts/slice.py`; all other settings stay on the base profile in
[`docs/printer.md`](../../docs/printer.md).

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| `enable_support` | `0` | Zero overhangs; matches the shared calibration plate process | `/print-setup 2026-12-06`, user |
| `brim_type` | `no_brim` | Base profile; keeps bed-side base edges clean | `docs/printer.md` |
| `layer_height` | `0.20` | Matches `LAYER_HEIGHT` in `light_cad/tolerances.py` | `docs/printer.md` |
| `wall_loops` | `4` | Calibrates with the real base profile (`slow - 0.20mm Standard @BBL A1`) | `docs/printer.md` |
| `sparse_infill_density` / `pattern` | `15%` / `alignedrectilinear` | Unchanged base profile | `docs/printer.md` |
| `elefant_foot_compensation` | `0.075` | Keep constant across all 3 calibration prints | `docs/printer.md` |
| `xy_hole_compensation` / `xy_contour_compensation` | `0` / `0` | Stay 0 so the probe measures raw printer shrinkage | `docs/printer.md` |
| `detect_thin_wall` | `0` | Keep base profile so the gauge measures what normal prints produce | `docs/printer.md` |

### How to measure

Calliper on each wall and rib at mid length, two readings 3 mm apart, and write the mean; note
which walls are missing, broken, hollow or only partly filled. A wall thinner than the printer can
make is dropped by the slicer or comes out as a single thin line.

## Geometry choices

- **Walls 6 mm tall, 10 mm long.** A 0.4 mm wall of that size is a fair test for a clip or a lid
  lip without using much plastic.
- **Ribs 0.6 mm high.** Raised details on real parts are usually a few layers; 3 layers is the
  least that reads as relief.
- **Pitch 9 mm** keeps 7 mm of air between the thickest wall and the next, so neighbouring walls
  do not fuse; the 4.5 mm labels fit inside the column.
- **Base 1.2 mm** (six layers): it holds the strip together without adding warp or plastic.
- **Labels the same height as the ribs** (0.6 mm), so they print in the same layers.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Strip with walls and raised details 0.4 to 2 mm, labelled | Label font first 3.5 mm; raised to 4.5 mm after zooming the render | |
