# Print issues

> Cross-part index of lessons from printed parts. The detail (what was measured, which fix was
> tried, what came out) lives in the "Print issues" section of each part's README; a line goes
> here only when the lesson applies to other parts. Added with `/print-issue <part>`; read by
> `/print-setup` before proposing a print.

A lesson is written after a measured print confirms it, not before. A tolerance that turns out
wrong is not edited here or in `light_cad/tolerances.py`: it goes to the
[`fit-calibration`](probes/fit-calibration.md) probe.

## Cause layer

| Layer | Cause | Typical sign |
| --- | --- | --- |
| **a** | Design: the model or the spec is wrong | The printed part matches the model, and the model does not match the spec |
| **b** | Orientation or slicer settings | Defect follows the layers, a face, a hole axis or a setting |
| **c** | Material or printer state | Wet filament, dirty plate, flow or first layer not calibrated; varies from print to print |
| **d** | Tolerance not yet calibrated | A small, consistent error on fits or holes while a to c are clean |

## Lessons

| Date | Part | Symptom | Cause layer | Lesson |
| --- | --- | --- | --- | --- |
| | | | | |

Background reading for diagnosis: [`references/fdm-troubleshooting/`](references/fdm-troubleshooting/ATTRIBUTION.md)
(generic FDM Problem/Cause/Solution guide, CC BY 4.0).
