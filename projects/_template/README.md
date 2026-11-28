# <Part name>

> <One line: what it is and where it is used.>

| | |
| --- | --- |
| **Status** | 🔲 specification · 🚧 modelling · 🖨️ printed · ✅ in use |
| **Design** | AI (Claude + build123d) · by hand |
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

| With what | Type | Clearance (`common/tolerances.py`) |
| --- | --- | --- |
| | press · sliding · loose | `CLEARANCE_…` |

### Printing

| | |
| --- | --- |
| **Material** | |
| **Orientation** | <which face rests on the bed> |
| **Supports** | no supports (preferable) · <where> |
| **Maximum size** | <bed volume, from `docs/printer.md`> |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

Log for the probe `docs/probes/ai-cad-workflow.md`. One row each time the script had to be
corrected.

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | | | |
