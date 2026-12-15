# Calibration: pin and socket clearance

> Nine loose pins and a plate with nine sockets, each pair with a clearance from 0.10 to 0.50 mm
> per side in 0.05 steps, to find which clearance gives a press, a slide and a loose fit.

| | |
| --- | --- |
| **Status** | 🚧 modelled on 2026-11-04; waiting to be printed |
| **Design** | AI (Claude + build123d) |
| **Script** | [`clearance.py`](clearance.py) |

Harness of the [`fit-calibration`](../../docs/probes/fit-calibration.md) probe, phase 2 of the
[roadmap](../../docs/roadmap.md): it gives `CLEARANCE_PRESS`, `CLEARANCE_SLIDE` and
`CLEARANCE_LOOSE` of `light_cad/tolerances.py`. It is **not**
[`calibration-fit`](../calibration-fit/README.md), the 1.0 to 2.0 mm axle-hole plate (printed
and measured 2026-11-01), which stays as it is; see `docs/decisions.md`, 2026-11-04.

## Specification

### Function

Nine round pins, all with the same shaft, and one plate with nine through sockets. The socket of
each pair is modelled at `PIN_DIAMETER + 2 × clearance`, with **no `HOLE_OVERSIZE`**: the
clearances found already include whatever the printer closes the hole by, for a round vertical
socket like this one. Try every pin in its socket by hand and write which fit it gives.

The label is the clearance per side in mm (`0.10` to `0.50`), on the plate above each socket
and on the head of each pin, so loose pins never get mixed up.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Pin shaft diameter | 6 | ± 0.001 | The same for every pair, so only the socket changes |
| Smallest clearance per side | 0.10 | ± 0.001 | (socket − shaft) / 2 of the first pair |
| Largest clearance per side | 0.50 | ± 0.001 | Same, last pair |
| Clearance step | 0.05 | ± 0.001 | Spacing between neighbouring pairs |
| Head diameter | 14 | ± 0.001 | Wider than the largest socket (7.0), so the head stops the pin |
| Socket plate thickness | 6 | ± 0.001 | Contact length: equal to the shaft diameter, enough to feel the fit |
| Lead chamfer | 0.4 | ± 0.001 | 45° chamfer on each pin tip and on the bed-side mouth of each socket; see below |

Socket diameters: 6.20, 6.30, 6.40, 6.50, 6.60, 6.70, 6.80, 6.90, 7.00 mm. The nine clearances
are asserted one by one in
[`tests/test_calibration_clearance.py`](../../tests/test_calibration_clearance.py).

### Print

| | |
| --- | --- |
| **Material** | PLA first; PETG needs its own pass (see the probe) |
| **Orientation** | as modelled: plate flat, pins standing on their tips with the head up |
| **Supports** | none: a 45° cone under each head carries the head |
| **Settings** | the profile recorded in [`docs/printer.md`](../../docs/printer.md), unchanged between prints |
| **Bed** | 142 × 36 mm in a 256 × 256 mm bed |
| **Plastic** | model volume 16.7 cm³ (20.7 g of PLA if it were solid); less with sparse infill |
| **Repeats** | 3 prints, per the probe's rule |

Print the pins and the plate **in the same job**, so they share temperature, flow and cooling.
Keep Bambu Studio's elephant-foot compensation at the same value in all 3 prints and write it
down (see the probe and [`docs/printer.md`](../../docs/printer.md)).

#### Slicer settings

Proposed on `2026-12-06` and confirmed by the user. [`print.json`](print.json) holds the
override for `scripts/slice.py`; all other settings stay on the base profile in
[`docs/printer.md`](../../docs/printer.md).

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| `enable_support` | `0` | 45-degree cones under the pin heads are self-supporting; matches the shared calibration plate process | `/print-setup 2026-12-06`, user |
| `brim_type` | `no_brim` | Base profile; keeps the 0.4 mm lead chamfers clean on the 9 pin tips and socket mouths (ensure clean Textured PEI plate) | `docs/printer.md` |
| `layer_height` | `0.20` | Matches `LAYER_HEIGHT` in `light_cad/tolerances.py` | `docs/printer.md` |
| `wall_loops` | `4` | Calibrates with the real base profile (`slow - 0.20mm Standard @BBL A1`) | `docs/printer.md` |
| `sparse_infill_density` / `pattern` | `15%` / `alignedrectilinear` | Unchanged base profile | `docs/printer.md` |
| `elefant_foot_compensation` | `0.075` | Keep constant across all 3 calibration prints | `docs/printer.md` |
| `xy_hole_compensation` / `xy_contour_compensation` | `0` / `0` | Stay 0 so the probe measures raw printer shrinkage | `docs/printer.md` |

## Geometry choices

- **Shaft Ø6 mm, contact length 6 mm.** Big enough that 0.1 to 0.5 mm is a clear fraction of the
  diameter and the pin does not snap; small enough to print nine pairs in about 17 cm³. A contact
  length equal to the diameter avoids a pin that tilts and jams.
- **Loose pins** (not a comb on a bar): a pin on a bar cannot be tried alone, and the others
  would fight each other.
- **Lead chamfer, 0.4 mm (`LEAD_CHAMFER`).** Pins print standing on their tips and the plate
  prints on the bed, so the first layers can flare (elephant's foot) exactly where the pin enters
  and exits. Without a chamfer the fit would measure that flare, which a calliper at mid height
  does not see. A 45° chamfer of 0.4 mm (two layers, one nozzle width) on the pin tip and on the
  bed-side edge of each socket removes the flare from the contact zone. 0.4 mm is a design
  choice, not a measured value. The clearance is unchanged along the 5.6 mm of contact left, and
  the top mouth of each socket has no chamfer. Insert each pin **tip first, from the top face**
  (the side away from the bed); it leaves through the chamfered mouth. Measure the shaft and the
  socket away from the chamfers (mid height).
- **Vertical axes** for pins and sockets, like the vertical holes of `calibration-fit`. A
  horizontal pin and socket is a different fit and is not tested here.
- **Head up, 45° cone, flat top with the label.** Prints without supports, and the end on the
  bed is the shaft tip, whose diameter is what is measured.
- **Pitch 11 mm for sockets** leaves 4 mm of material between the largest sockets.
- **Labels** bold, 4.5 mm font and 0.6 mm raised; the head's 14 mm face fits `0.10`.

## Reading the result

For each pair write how the pin behaves (the probe has the exact scale) and measure the shaft and
the socket with the calliper. The decision rule is in the probe, not here.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

| # | What was asked or fixed | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Pin and socket coupon, 0.10 to 0.50 mm per side in 0.05 steps, labelled | Label font first 3.2 mm, a blob in the render; raised to 4.5 mm | |
| 2 | Review: first-layer flare could decide the fit | No chamfer on the pin tip or the bed-side socket mouth; added `LEAD_CHAMFER` = 0.4 mm | |
