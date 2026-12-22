# FDM design rules

The numbers are the **generic starting values** of `light_cad/tolerances.py` for a 0.4 mm nozzle,
0.2 mm layers and PLA or PETG. They are not calibrated for the user's printer: say so.

## Fits

Clearances are **per side** (a 20 mm pin in a sliding fit needs a hole
that prints at 20.4 mm; see Holes).

| Fit | Per side | Behaviour |
| --- | --- | --- |
| Press | 0.1 mm | Goes in with force and stays |
| Sliding | 0.2 mm | Goes in by hand, moves with some friction |
| Loose | 0.4 mm | Turns or moves freely |

Never model two mating parts at the same nominal size. Say which fit each interface is.

Before a long print that depends on a fit, suggest a **small coupon**: only the mating feature,
at two or three clearances, printed in the same material and orientation. Measure it, then choose.

## Holes

Vertical holes print small: add **0.3 mm to the diameter**. Clearance holes for metric screws,
with that already included: M2 2.7, M2.5 3.2, M3 3.7, M4 4.8, M5 5.8 mm. A horizontal hole that
must be round needs a teardrop top or another orientation.

## Geometry

- Walls at least 1.2 mm (three perimeters), floors and roofs at least 0.8 mm, finest detail
  0.8 mm. Prefer multiples of the nozzle width and layer height.
- Unsupported overhangs at most 45 degrees from vertical.
- A 45 degree chamfer, not a fillet, on edges that touch the bed.
- A flat face with enough area for the first layer; check the part fits the user's bed.
- Orient clips, snap fits and loaded ribs so tension runs along the layers, not across them.
- One solid printable without supports if possible; if not, say where they go and why.

## Printing

Decide orientation, then supports, then slicer settings, each with a reason. Mark a default or a
guess as such. Ask which printer and material the user has instead of assuming them.

## Diagnosing a printed part

1. Collect facts: material, orientation, supports, settings, what calipers measured against
   what was expected, and where the defect is. Do not infer a measurement from a photo.
2. Find the cause layer: design, orientation or slicer, material or printer state, or clearance
   not yet calibrated.
3. Change **one thing** per reprint, then measure again and record the result.

One print is not enough to change the general clearances: that needs a calibration test.
