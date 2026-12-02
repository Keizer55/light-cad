# Printer

> The machine every part in this repo is printed on. The tolerances in `common/tolerances.py`
> are calibrated for it (phase 2); a part's README takes its bed size and material from here.

Status of each value: ✅ given by the user · ⚠️ the printer's factory default, not confirmed ·
❓ missing. Change a value here when the hardware changes, and say the date.

## Machine

| | Value | Status |
| --- | --- | --- |
| **Model** | Bambu Lab A1 | ✅ 2026-10-30 |
| **Build volume** | 256 × 256 × 256 mm | ⚠️ manufacturer's figure |
| **Nozzle** | 0.4 mm (the one the A1 ships with) | ⚠️ confirm it is the installed one |
| **Build plate** | Textured PEI Plate | ✅ 2026-12-02 (user) |
| **Slicer** | Bambu Studio | ✅ 2026-11-04 (user; also used for the lamp) |
| **Slicer version** | 2.9.2.62 | ✅ 2026-12-02 (user) |

## Materials

One row per filament actually loaded. On 2026-11-04 the user said "PLA or PETG" and nothing
else: which one is loaded now, its brand and its colour are unknown. Brand and colour matter: the fit calibration is valid
for the material it was measured with.

| Material | Brand / colour | Used for | Status |
| --- | --- | --- | --- |
| PLA | ❓ | The first calibration pass; opaque blocks of the lamp, the fit sample's plug | ✅ material 2026-11-04 (user: PLA or PETG); brand and colour ❓ |
| PETG | ❓ | Nothing yet. Needs its own calibration pass: the PLA numbers do not carry over | ✅ material 2026-11-04 (user: PLA or PETG); brand and colour ❓ |
| PLA, translucent | ❓ | The lamp's middle block, the fit sample's socket | ❓ |

## Print profile

The profile the calibration (phase 2) is run with. Any part printed with another profile
cannot assume the calibrated tolerances.

| | Value | Status |
| --- | --- | --- |
| **Elephant-foot compensation** | ❓ the value set in Bambu Studio; keep it constant across the 3 calibration prints (no default assumed) | ❓ |
| **Layer height** | 0.2 mm (`LAYER_HEIGHT` in `common/tolerances.py`) | ⚠️ default |
| **Walls** | ❓ (3 perimeters assumed by `MIN_WALL` = 1.2 mm) | ❓ |
| **Infill** | ❓ | ❓ |
| **Profile name in Bambu Studio** | ❓ | ❓ |

The same profiles, exported as JSON, go in [`printer/bambu-studio/`](../printer/bambu-studio/README.md)
so that `scripts/slice.py` slices with exactly what you print with.

## Calibration

The values of `common/tolerances.py` are textbook values until the
[`fit-calibration`](probes/fit-calibration.md) probe is run on this machine, and none of them has
been changed. Printed so far, with the material and profile not recorded:

| Date | Piece | What was measured |
| --- | --- | --- |
| 2026-11-01 | `calibration-fit` | A 1.4 mm axle fitted best in the 1.7 mm hole. A data point for the probe, not a decision |

The coupons for the real calibration are modelled (2026-11-04) and waiting to be printed:
`calibration-holes`, `calibration-clearance` and `calibration-walls`. The calibration is valid for
one material and one profile: the first pass is PLA, and PETG gets its own.
