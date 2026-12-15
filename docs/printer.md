# Printer

> The machine every part in this repo is printed on. The tolerances in `light_cad/tolerances.py`
> are calibrated for it (phase 2); a part's README takes its bed size and material from here.

Status of each value: ✅ given by the user · ⚠️ the printer's factory default, not confirmed ·
❓ missing. Change a value here when the hardware changes, and say the date.

## Machine

| | Value | Status |
| --- | --- | --- |
| **Model** | Bambu Lab A1 | ✅ 2026-10-30 |
| **Build volume** | 256 × 256 × 256 mm | ✅ 2026-12-06 (`printer/bambu-studio/machine.json`) |
| **Nozzle** | 0.4 mm (`Bambu Lab A1 0.4 nozzle` in `machine.json`) | ✅ 2026-12-06 (user) |
| **Build plate** | Textured PEI Plate | ✅ 2026-12-02 (user) |
| **Slicer** | Bambu Studio | ✅ 2026-11-04 (user; also used for the lamp) |
| **Slicer version** | 2.9.2.62 | ✅ 2026-12-02 (user) |

## Materials

One row per filament actually loaded. Regular PLA is loaded now (`2026-12-06`), while filament brand and colour are still `❓`. Brand and colour matter: the fit calibration is valid
for the material it was measured with.

| Material | Brand / colour | Used for | Status |
| --- | --- | --- | --- |
| PLA | ❓ | The first calibration pass; opaque blocks of the lamp, the fit sample's plug | ✅ loaded now (regular PLA, 2026-12-06); brand and colour ❓ |
| PETG | ❓ | Nothing yet. Needs its own calibration pass: the PLA numbers do not carry over | ✅ material 2026-11-04 (user: PLA or PETG); brand and colour ❓ |
| PLA, translucent | ❓ | The lamp's middle block, the fit sample's socket | ❓ |

## Print profile

The profile the calibration (phase 2) is run with. Any part printed with another profile
cannot assume the calibrated tolerances. Values below come from the exported presets in
`printer/bambu-studio/` (and their flattened values from Bambu Studio 2.9.2.62).

| | Value | Status |
| --- | --- | --- |
| **Profile name in Bambu Studio** | `slow - 0.20mm Standard @BBL A1` (inherits `0.20mm Standard @BBL A1`) | ✅ 2026-12-06 (`printer/bambu-studio/process.json`) |
| **Filament preset** | `Generic PLA @BBL A1` (nozzle 220 °C, textured PEI bed 65 °C) | ✅ 2026-12-06 (`printer/bambu-studio/filament.json`) |
| **Elephant-foot compensation** | 0.075 mm (keep constant across all 3 calibration prints) | ✅ 2026-12-06 (inherited from `0.20mm Standard @BBL A1`) |
| **Layer height** | 0.20 mm (initial layer 0.20 mm; matches `LAYER_HEIGHT` in `light_cad/tolerances.py`) | ✅ 2026-12-06 (inherited from `0.20mm Standard @BBL A1`) |
| **Walls** | 4 wall loops (`wall_loops: 4`, outer 0.42 mm / inner 0.45 mm, classic) | ✅ 2026-12-06 (`printer/bambu-studio/process.json`) |
| **Infill** | 15 %, `alignedrectilinear` | ✅ 2026-12-06 (`process.json` + inherited density) |
| **Supports / brim** | `enable_support: 1` (tree auto, build plate only), `brim_type: no_brim` | ✅ 2026-12-06 (`printer/bambu-studio/process.json`) |

### Speed and acceleration

`slow` is the profile the user normally prints with, made to lower speed and acceleration: it
prints slower and with fewer jerky movements (2026-12-15). Compared with
`0.20mm Standard @BBL A1`, it changes these values:

| Setting | Standard | `slow` |
| --- | --- | --- |
| Default acceleration (`default_acceleration`) | 6000 mm/s² | **2500 mm/s²** |
| Outer wall acceleration (`outer_wall_acceleration`) | 5000 mm/s² | **2500 mm/s²** |
| Travel acceleration (`travel_acceleration`) | 10000 mm/s² | **2500 mm/s²** |
| First-layer travel acceleration (`initial_layer_travel_acceleration`) | 6000 mm/s² | **2500 mm/s²** |
| Travel speed (`travel_speed`) | 700 mm/s | **300 mm/s** |

The printing speeds are still the standard ones: outer wall 200 mm/s, inner wall 300 mm/s, sparse
infill 270 mm/s, internal solid infill and gap infill 250 mm/s, top surface 200 mm/s, first layer
50 mm/s (its infill 105 mm/s). Also unchanged: first-layer acceleration 500 mm/s² and top-surface
acceleration 2000 mm/s². On a small part, slicing with `slow` instead of the standard speeds took
the estimate from 22 min 49 s to 25 min 21 s (about 11 % longer), with the same filament.

Checked on 2026-12-15: the preset in Bambu Studio and `printer/bambu-studio/process.json` are
identical.

The same profiles, exported as JSON, go in [`printer/bambu-studio/`](../printer/bambu-studio/README.md)
so that `scripts/slice.py` slices with exactly what you print with.

## Calibration

The values of `light_cad/tolerances.py` are textbook values until the
[`fit-calibration`](probes/fit-calibration.md) probe is run on this machine, and none of them has
been changed. Printed so far, with the material and profile not recorded:

| Date | Piece | What was measured |
| --- | --- | --- |
| 2026-11-01 | `calibration-fit` | A 1.4 mm axle fitted best in the 1.7 mm hole. A data point for the probe, not a decision |

The coupons for the real calibration are modelled (2026-11-04) and waiting to be printed:
`calibration-holes`, `calibration-clearance` and `calibration-walls`. The calibration is valid for
one material and one profile: the first pass is PLA, and PETG gets its own.
