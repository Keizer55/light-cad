---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: threads-gears-library
title: Which library draws threads and gears
question: >-
  Which library gives valid, non-interfering thread and gear pairs with clearance or backlash as a
  parameter, next to the pinned build123d 0.13, with the fewest new packages?
status: en-curso
started: 2026-12-16
decided:
verdict: abierto
evidence:
headline: >-
  (pending)
harness: scripts/probes/threads-gears-library.py
run: python scripts/probes/threads-gears-library.py
raw: artifacts/probes/threads-gears-library/   # ignored by git
experiments: [LC-E06]
---

# Which library draws threads and gears

> It comes from the [roadmap](../roadmap.md) section "Threads and gears" (started 2026-12-16).
> The `threads-gears` skill and the `calibration-thread` / `calibration-gear` coupons depend on it.
> Everything here comes from running the harness; nothing comes from a library's README.

## Question

Drawing an involute or a helical thread profile by hand is slow and easy to get wrong, and
[references.md](../references.md) already lists libraries that return `build123d` solids. Which one
should the repo depend on, given that a new dependency is a cost (security review, pins, breakage
when `build123d` moves)?

## What the result would decide

Written on 2026-12-16, **before installing any candidate**.

Reference cases (sizes are the probe's, not the coupons'; clearances are guesses, the coupons
measure the real ones):

| Case | What is built |
| --- | --- |
| T1 | External M8×1.25 thread, 12 mm long, and the matching internal thread in a Ø16 × 12 mm nut, 0.20 mm radial clearance |
| T2 | External Tr10×2 trapezoidal thread, 12 mm long, and its internal thread in a Ø18 × 12 mm nut, 0.20 mm radial clearance |
| G1 | Spur pair, module 1.5, 20 and 30 teeth, 20° pressure angle, 6 mm face width, 0.20 mm backlash, placed at the theoretical centre distance (37.5 mm) |

Hard criteria, pass or fail per library and case:

- **H1** It installs next to `build123d==0.13.0` without changing that pin, and `pip check` is
  clean. A package that is not on PyPI passes only if it installs from git at a pinned commit.
- **H2** Each body is one valid solid (`is_valid`, a single `Solid`, volume > 0).
- **H3** The mating pair does not interfere: intersection volume < 0.01 mm³ in the assembled
  position (for threads, the nut on the bolt; for G1, both gears at 37.5 mm, rotated to mesh).
- **H4** Each case builds in < 60 s on the probe machine (tests and catalog regeneration build it).
- **H5** Clearance (threads) or backlash (gears) is a parameter of the API, or follows directly
  from a documented diameter or offset parameter.
- **H6** `light_cad.export.export_all` writes STEP and STL without error.
- **H7** Licence MIT or Apache-2.0.

Decision rules:

- **Threads**: among the libraries that pass all hard criteria on T1 **and** T2, take the one that
  adds the fewest new packages to the environment; on a tie, the faster total build of T1 + T2.
- If no library passes T2 but one passes T1 → adopt it for ISO threads, verdict *condicional*, and
  trapezoidal threads wait for a second look.
- **Gears**: same rule on G1, counting as "new" only the packages that the thread choice does not
  already bring.
- If no library passes a case → that feature is modelled in the part script with native
  `build123d` (`Helix` sweep or an involute from points), and the skill says so.

## Setup

| | |
| --- | --- |
| **Data** | The three reference cases above, fixed in the harness |
| **Machine** | Cloud container (Linux, Python 3.13.18). The user's machine is Windows with Python 3.14: a dependency that passes here is re-checked there before pinning |
| **Versions** | `build123d` 0.13.0 · candidates as installed by the harness run (versions in the results) |
| **Alternatives** | Threads: `bd_warehouse` (`thread.py`) · `kevmasajedi/123DScrew`. Gears: `bd_warehouse` (`gear.py`) · `py_gearworks` |

## Metrics

Pass/fail on H1–H7, build time per case, intersection volume of each pair, and the number of new
packages each candidate brings (`pip install` into a copy of the project environment, diffed with
`pip freeze`).

## Results

(pending)

## How to repeat

```bash
python scripts/probes/threads-gears-library.py
```

The raw output is left in `artifacts/probes/threads-gears-library/<YYYYMMDD_HHMMSS>/`.

## Limits

- It checks geometry, not printing: whether a 0.20 mm clearance works on the A1 is for the coupons.
- One size per case: a library that fails at another size would not be caught here.
