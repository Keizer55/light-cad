# <Part name>

> <One line: what it is and where it is used.>

| | |
| --- | --- |
| **Status** | 🔲 specification · 🚧 modelling · 🖨️ printed · ✅ in use |
| **Design** | AI (build123d) · by hand |
| **Script** | [`part.py`](part.py) |

## Sketch

<If the part comes from a drawing or a photo: `boceto.jpg` in this folder, and a line saying what
it shows. If not, delete this section.>

## Specification

Written **before** the code. It is what is given to the LLM and what is measured with the
calipers. If there is a sketch, it comes from it; the measures the sketch does not give are asked
for, not assumed.

### Function

<What the part has to do, and which other parts or objects it lives with.>

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical |
| --- | --- | --- | --- |
| | | ± | |

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| | press · sliding · loose | `CLEARANCE_…` |

### Printing

| | |
| --- | --- |
| **Material** | |
| **Orientation** | <which face rests on the bed> |
| **Supports** | no supports (preferable) · <where> |
| **Maximum size** | <bed volume, from `docs/printer.md`> |

#### Slicer settings

Proposed with `print-setup` (`/print-setup <part>` in Claude Code) and confirmed by the user. A value that is a default or a
guess says so in "why". [`print.json`](print.json) holds the same values for `scripts/slice.py`;
keep both in step, and keep the orientation equal to `PRINT_ROTATIONS` in the script.

| Setting | Value | Why | Source |
| --- | --- | --- | --- |
| | | | `print-setup YYYY-MM-DD` · `user` |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## Print issues

Problems found on the printed part. One row per symptom; the cause layer is **a** design,
**b** orientation or slicer, **c** material or printer state, **d** tolerance not yet
calibrated (see [`docs/print-issues.md`](../../docs/print-issues.md)). Filled with the
`print-issue` workflow (`/print-issue <part>` in Claude Code). Change one thing per reprint, and
fill in the result after measuring.

| Date | Print | Symptom | Measured | Cause (a–d) | Fix tried | Result |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | pending |

## AI iterations

Log for the probe `docs/probes/ai-cad-workflow.md`. One row each time the script had to be
corrected.

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | | | |
