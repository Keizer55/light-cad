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
| **Build plate** | ❓ textured PEI (the plate the A1 ships with) or another | ❓ |
| **Slicer** | Bambu Studio | ✅ (used for the lamp) |
| **Slicer version** | ❓ | ❓ |

## Materials

One row per filament actually loaded. Brand and colour matter: the fit calibration is valid
for the material it was measured with.

| Material | Brand / colour | Used for | Status |
| --- | --- | --- | --- |
| PLA | ❓ | Opaque blocks of the lamp, the fit sample's plug | ❓ |
| PLA, translucent | ❓ | The lamp's middle block, the fit sample's socket | ❓ |

## Print profile

The profile the calibration (phase 2) is run with. Any part printed with another profile
cannot assume the calibrated tolerances.

| | Value | Status |
| --- | --- | --- |
| **Layer height** | 0.2 mm (`LAYER_HEIGHT` in `common/tolerances.py`) | ⚠️ default |
| **Walls** | ❓ (3 perimeters assumed by `MIN_WALL` = 1.2 mm) | ❓ |
| **Infill** | ❓ | ❓ |
| **Profile name in Bambu Studio** | ❓ | ❓ |

## Calibration

Nothing measured yet. The values of `common/tolerances.py` are textbook values until the
[`fit-calibration`](probes/fit-calibration.md) probe is run on this machine; the lamp's fit
sample (`projects/lamp-fit-sample/`) gives the first data point.
