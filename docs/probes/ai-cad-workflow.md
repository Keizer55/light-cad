---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: ai-cad-workflow
title: Designing parts with AI versus Fusion 360
question: >-
  With which approach does an AI reach a printable part that meets its specification sooner, and
  how much human time does it save compared with designing it by hand in Fusion 360?
status: por-medir
started: 2026-10-23
decided:
verdict: abierto
evidence:
headline:
harness: projects/<pieza>/README.md   # iteration log per part (phase 3); suite in phase 4
run: <to be defined in phase 4>
raw: artifacts/probes/ai-cad-workflow/   # transcripts, renders and intermediate STL; ignored by git
experiments: [LC-E03, LC-E05]
---

# Designing parts with AI versus Fusion 360

> The goal of the project. Phase 3 of the [roadmap](../roadmap.md) provides the Claude + build123d
> log on real parts; phase 4 compares approaches on a fixed battery.

## Question

Is it worth designing my parts by describing them to an LLM instead of drawing them? And with
which language or tool: Claude + build123d, Claude + OpenSCAD, Claude + CadQuery, Claude driving
SolidCraft through MCP, Claude + Sculta, Claude 3D Builds or a text-to-CAD service?

## What the result would decide

Written before measuring (2026-10-23).

- If Claude + build123d gets the valid part (all critical measures within tolerance) with fewer
  human minutes than Fusion in at least 2 out of 3 cases → it is the default workflow.
- If another candidate needs clearly fewer iterations (30 % fewer or more) with the same quality →
  the reference language is changed and the build123d decision in `decisions.md` is reopened.
- If a type of part (organic curves, threads) fails with all candidates → that type keeps being
  made by hand and it is noted as a condition.

## Setup

| | |
| --- | --- |
| **Data** | Specifications of the phase 3 parts + 2–3 new ones of increasing difficulty |
| **Machine** | Local machine; printer from `docs/printer.md` |
| **Versions** | Claude model and versions of each tool, fixed when measuring |
| **Alternatives** | Claude + build123d · Claude + OpenSCAD · Claude + CadQuery · Claude + SolidCraft via MCP · Claude + Sculta · Claude 3D Builds · text-to-CAD service · Fusion 360 by hand (reference) |

**SolidCraft** (added 2026-10-26): open-source parametric CAD in Rust, with constrained sketches
and an operation history in the style of Fusion, and an MCP server with which an agent models. It
is the only candidate in which Claude does not write a script but operates the CAD with tools, so
it measures whether that iterates better than writing code. Each round in which the user reviews
the part and asks for a change counts as one iteration, as with the others. Before measuring it,
it has to be checked that it exports STEP and its version fixed (v0.13 on 2026-10-26, still
early), and `/security-review` run when adding it to the environment.

**Sculta** (added 2026-12-12): [wrong-nebula/sculta](https://github.com/wrong-nebula/sculta), a Rust
modelling engine made for agents, with its own short declarative language, a CLI and an MCP server.
It measures whether a language designed for LLMs needs fewer iterations than Python. What is known
comes from its docs; nothing was installed or run. Its kernel works on polyhedral meshes: STEP
keeps exact surfaces only in some cases and falls back to flat facets in the rest, so before
measuring it, check the diameter of a hole and a fit in its STEP and STL against build123d. Its
published benchmarks are its own and compare with Blender, not with build123d. Very young (repo
created 2026-12-02, v0.4.6): fix the version and run `/security-review` before adding it.

**Claude 3D Builds** (added 2026-12-22): a beta that designs parts in chat, on Pro, Max and Ultra
plans, on web, desktop, iOS and Android; it uses more of the plan's limits than a typical chat. It
starts from text, photos, sketches or files (STEP, STL, 3MF, OBJ, DXF, SVG) and exports STEP, STL
and 3MF. Exact sizes can be typed per part, and there is a Measure tool, hand editing and versions.
STEP export has the shapes but no feature history, and meshes cannot be exported as STEP. Physics
and stress tests are estimates, and stress tests take one part at a time. Not stated in the official
pages: engine, source code or script, clearances, printability checks, API or MCP access
([help page](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds) and
[announcement](https://claude.com/changelog/design-3d-parts-in-claude), read on 2026-12-22; nothing
was tried). It measures whether a general product, with no script or repo, reaches the same critical
measures with fewer iterations and human minutes. It gets the same specification and the same
clearance values as the others; its STEP is measured with `light_cad/measure.py`, and each round in
which the user asks for a change counts as one iteration. Note the date and the model shown when
measuring, because a hosted product changes without a version number.

## Metrics

Per part and candidate: valid solid (yes/no) · critical measures within tolerance (n of m) ·
iterations until printable · prints until valid · minutes of human intervention.

## Results

| Part | Candidate | Valid | Measures OK | Iterations | Prints | Human minutes |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

## Decision (YYYY-MM-DD)

<Pending.>

## Limits

- It measures small, functional parts; it says nothing about assemblies or decorative parts.
