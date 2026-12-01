---
# Probe card. /project-audit reads it from shared-standard; keep it in sync with the body.
id: agent-render
title: How the agent sees the part
question: >-
  Which render method lets Claude describe a part's geometry correctly, without heavy
  dependencies and in under 10 s?
status: medido
started: 2026-10-23
decided: 2026-10-24
verdict: adoptar
evidence: A
headline: >-
  A (edges + Pillow) and B (pyvista) both get 15/15 features with 0 hallucinations; A wins with
  0 new dependencies and < 1 s per part
harness: scripts/probes/agent-render.py
run: python scripts/probes/agent-render.py
raw: artifacts/probes/agent-render/   # ignored by git
experiments: [LC-E04]
---

# How the agent sees the part

> It comes from principle 1 of the [roadmap](../roadmap.md) (verify before generating).
> `scripts/render.py` depends on it and, with it, the AI design loop of phases 3 and 4.

## Question

To iterate alone, Claude has to see what it has modelled. It can read PNG, not SVG or STL. Which
way of producing PNG views gives it enough information to detect shape errors?

## What the result would decide

First version on 2026-10-23; made concrete on 2026-10-24, **before generating any render**: the
parts, the list of features, the thresholds and the evaluation protocol were fixed, which in the
first version were left as "describe well".

**Valid method** = meets all three conditions at once:

1. **Hit ≥ 13 of 15 features** from the [fixed list](#features-that-are-scored), summed over the 3
   parts.
2. **At most 1 hallucination** in total: a feature stated that the part does not have (a hole
   that does not exist, a fillet where there is a chamfer…).
3. **No miss on the defect features** (marked ⚠): they are deliberate asymmetries, the kind of
   error the render has to make visible. A method that does not see them is no use for iterating
   even if it gets everything else right.

**Choice rule**, in order:

- Among the valid methods, **the one that adds the fewest new dependencies** is adopted; if they
  tie, the fastest. A difference of 1 feature is not considered a better result (the sample is 15).
- If the valid method goes over **10 s per part** (median, 4 views), it is adopted anyway if it is
  the only valid one and the cost is noted; if another valid one is under 10 s, that one wins.
- If **none is valid** → the one with the most features hit is adopted as provisional, the verdict
  stays *conditional* and phase 1 is not closed with it: the lighting, the number of views or the
  resolution is reviewed before moving on to alternative C.

**Order of testing**: A and B are always tried. C (viewer + browser capture) only if neither A nor
B is valid: it is the heaviest (server, automated browser) and the choice rule would discard it in
favour of any other valid one.

## Setup

| | |
| --- | --- |
| **Data** | 3 parts, defined in the harness (they are fixtures of the probe, not parts of `projects/`): `example-box` as is (the part was deleted from `projects/` on 2026-12-01; the harness now builds the same box itself), `bracket` (an angle bracket with holes on two faces) and `flanged-bushing` (a flanged bushing, with curves and a flat) |
| **Views** | 4 PNG per part, 800 × 800 px, white background: isometric, front (from −Y), top (from +Z) and side (from +X). Same cameras in all methods |
| **Machine** | Local machine, Windows 11 |
| **Versions** | build123d 0.13.0, Python 3.14, Pillow 13.0.0 |
| **Alternatives** | **A** build123d edge projection (`project_to_viewport`, visible solid and hidden dashed) drawn to PNG with Pillow · **B** Shaded mesh with VTK/pyvista off-screen, with edges marked · **C** `ocp_viewer` viewer + browser capture |

Alternative A replaces "`ExportSVG` → PNG" from the first version: rasterising SVG on Windows
needs the native cairo DLL (`cairosvg`), and drawing the projected edges directly gives the same
information without that dependency. Pillow is already in the venv (it comes with `ocp_vscode`); if
A wins, it is pinned in `requirements.txt`, but it is not counted as a new dependency.

### Features that are scored

Written before rendering. A feature counts as a hit only if the description states it explicitly
and correctly; if it does not mention it, or says it ambiguously, it is a miss.

| Part | # | Feature |
| --- | --- | --- |
| `example-box` | 1 | Rectangular prism, longer than wide and wider than tall |
| | 2 | One vertical through hole (top to bottom) |
| | 3 | The hole is centred on the top face |
| | 4 | Chamfer (not fillet) on all edges, the vertical ones too |
| | 5 | No other hole, recess or protrusion |
| `bracket` | 6 | L bracket: horizontal base and perpendicular vertical wall, on one edge of the base |
| | 7 | Two vertical through holes in the base |
| | 8 | One horizontal through hole in the wall, going through its thickness |
| | 9 | ⚠ The hole in the wall is off-centre towards one of the ends |
| | 10 | A triangular reinforcing rib in the corner between base and wall |
| `flanged-bushing` | 11 | Part of revolution: cylinder on a flange of larger diameter |
| | 12 | Central through hole along the axis |
| | 13 | Four through holes in the flange, spaced at 90° |
| | 14 | Concave fillet at the joint between cylinder and flange |
| | 15 | ⚠ A flat face (D-cut) on one side of the cylinder |

### Evaluation protocol

Whoever designs the parts knows what is in them, so cannot evaluate their renders. Each method is
evaluated by **a new agent, with no context**, that reads only the 12 PNG of that method (one agent
per method, so that what was seen with one does not help with another). It always receives this
same text:

> These are 4 views (isometric, front, top, side) of each of 3 mechanical parts for 3D printing.
> Read only the PNG files indicated, no other file in the repository. For each part describe its
> geometry in as much detail as you can: general shape and proportions, each hole (through or
> blind, direction, position, whether it is centred), edges (sharp, chamfer or fillet), ribs,
> recesses, flat faces and symmetries or asymmetries. If you are not sure of something, say so.

The description is scored against the feature table and saved in `artifacts/` next to the renders.

## Metrics

- **Features hit** (of 15), **hallucinations** and **⚠ features missed**, according to the protocol.
- **Seconds per part**: time to generate the 4 views from the already built solid, not counting
  Python start-up or imports. Median of 3 runs.
- **New dependencies**: packages that would have to be added to `requirements.txt` and are not
  already in the venv.

## Results

| Alternative | Features hit | Hallucinations | ⚠ missed | Seconds / part | New dependencies |
| --- | --- | --- | --- | --- | --- |
| A · edges + Pillow | **15 / 15** | 0 | 0 | 0.27 · 0.39 · 0.76 | 0 (Pillow is already there; it would be pinned) |
| B · pyvista shaded | **15 / 15** | 0 | 0 | 0.77 · 0.65 · 0.88 | 2 direct (`pyvista`, `vtk` 9.7.1), 19 packages with the transitive ones |
| C · viewer + browser | not tested | | | | |

Run `20261024_101304` (2026-10-24). The times are in the order `example-box` · `bracket` ·
`flanged-bushing`. Before evaluating, the designer looked at 3 PNG (A and B of `bracket` iso, B of
`flanged-bushing` top) only to check that the harness drew something correct; that does not count
as evaluation.

The evaluation was done on 2026-10-24 with one agent with no context per method (Claude Opus 5.5,
the same model that will design the parts). So that the paths would not give the parts away, the
PNG were copied to neutral names (`set-1`/`set-2`, `pieza-1/2/3`); the key is in `blind-key.txt`.
The two descriptions, copied as they are, are in `a/description.md` and `b/description.md`.

## What it says

1. **Both methods see everything: 15 of 15 features and 0 hallucinations each**, including the two
   ⚠ features. In addition, both agents give, without being asked, measurements that match the model
   to ±0.5 mm once the scale is assumed: the 12 × 12 × 4 mm rib, the hole in the wall 12 mm from
   the end and 21 mm high, and the D flat 7 mm from the axis, ending 6 mm from the flange.
2. **The hidden lines of A give what in B can only be deduced.** In A, that a hole is through is
   read from the dashed lines of the front and side views. In B it is deduced from the white
   background being visible in the top view.
3. **B brings in noise that the agent has to discard.** Its agent pointed out "little black dots"
   on the silhouettes and seam lines on the cylinders, and took them for render artefacts. This time
   they did not confuse it, but they are a possible source of hallucinations that A does not have.
4. **Time does not decide**: both methods take under 1 s per part, ten times below the limit.

## Hypotheses

- With prismatic parts and parts of revolution, well-projected edges give all the information and
  shading adds nothing. **What would refute it**: a part with free-form surfaces (lofts, sweeps)
  where A misses a feature that B gets.
- A scales badly with parts with many edges: the hidden lines overlap and the view becomes
  unreadable. **What would refute it**: a part of more than ~200 edges that A still describes well.

## Decision (2026-10-24)

**A is adopted**: edges projected with build123d and drawn with Pillow. Visible in solid line and
hidden in dashed, 4 views of 800 px with the same scale in all. It is the basis of
`scripts/render.py`. A and B tie on hits; by the rule written before measuring, the one that adds
the fewest dependencies wins: A adds 0 and B adds 19 packages. C was not tested because A and B
were valid.

**What would reopen it:** a real part from phases 3 or 4 in which the agent, looking at the renders
from A, does not see a feature of its specification, above all on free-form curved surfaces. In
that case this probe is repeated with that part, adding B.

## How to repeat

```bash
python scripts/probes/agent-render.py
```

Method B needs `pip install pyvista`, which is not in `requirements.txt`. The raw output is left in
`artifacts/probes/agent-render/<YYYYMMDD_HHMMSS>/`. The evaluation is not done by the harness: it
is repeated with the protocol above, a new agent per method.

## Limits

- **One evaluation per method**: it does not measure the model's variability. With 15 of 15 in
  both, the margin to the threshold (13) is 2 features.
- **Three simple parts**, of 13 to 27 faces each. It says nothing about parts with many edges or
  free-form surfaces (see Hypotheses).
- **The features do not score measurements**: an agent can get the shape right and be wrong by a
  millimetre. The critical measurements are checked by the measurements helper of phase 1, not by
  the render.
- **Both agents measured pixels**: the one for B did it with a Pillow script on the same PNG,
  without reading other files. This does not break the protocol, but it means that the hit rate
  measures "agent with tools + PNG", not just "looking".
