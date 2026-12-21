# Lens stand (horizontal, profile view)

> Parametric stand that holds a camera lens on its side, axis horizontal and
> side profile visible, on a low base with two shallow U-cradles. Catalogue
> template: one design, per-lens parameters.

| | |
| --- | --- |
| **Status** | 🚧 modelling |
| **Design** | AI (build123d) |
| **Script** | [`part.py`](part.py) |

## Specification

Written before the code, from the `soporte-horizontal-sony-fe-50` draft
(2026-12-21). Default parameter values are the orientative FE 50 f/1.8
estimates from a product photo scaled to the official 68.6 mm diameter;
they are **not** caliper measures and the defaults are not print-ready for
that lens until replaced.

### Function

Store and display a lens lying horizontally without tall walls hiding its
profile. Two cradles support smooth barrel bands only — never the focus or
zoom ring, switches, buttons or mount; a lens with a switch/button rests
with them facing up. Caps on, hood off, unless parameters say otherwise.
The central channel in the base is where cradle positions adjust per lens.

### Critical measures

Per lens, measured with calipers on the real lens:

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| Barrel diameter at front support band | per lens | ±0.2 | Sets the front saddle radius |
| Barrel diameter at rear support band | per lens | ±0.2 | Sets the rear saddle radius |
| Front support position from base end | per lens | ±0.5 | Keeps the cradle off the focus ring |
| Rear support position from base end | per lens | ±0.5 | Support spacing and balance |
| Total length with caps | per lens | ±0.5 | Minimum base length |

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| Lens barrel, with felt/rubber pad | loose | `RADIAL_CLEARANCE` 0.8 mm radial, pad included |

### Printing

| | |
| --- | --- |
| **Material** | PETG |
| **Orientation** | Base flat on the bed, cradles up; prints as one piece |
| **Supports** | No supports: saddle arc is shallow (±55°) |
| **Maximum size** | Base 96 × 86 mm at defaults, well inside the bed |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | pending first print |

## AI iterations

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Draft to part should be possible from MCP (2026-12-21) | Drafts had no path into the library; chosen route is a parametric catalogue template plus `create_project` on the server | |
