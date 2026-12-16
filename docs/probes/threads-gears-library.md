---
# Probe card. /project-audit reads this front matter; keep it in sync with the body.
id: threads-gears-library
title: Which library draws threads and gears
question: >-
  Which library gives valid, non-interfering thread and gear pairs with clearance or backlash as a
  parameter, next to the pinned build123d 0.13, with the fewest new packages?
status: medido
started: 2026-12-16
decided: 2026-12-16
verdict: adoptar
evidence: A
headline: >-
  bd_warehouse passes every hard criterion on M8 and Tr10x2 threads; for gears only py_gearworks
  has backlash (0.200 mm measured for 0.20 asked; bd_warehouse 0.000). One new package each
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

Run on 2026-12-16 (experiment LC-E06), `build123d` 0.13.0, Python 3.13.18, Linux container. H2–H4,
H6 and the backlash come from the harness; H1, H5 and H7 were checked by hand.

| Library | Case | H1 install | H2 valid solids | H3 overlap (mm³) | H4 build (s) | H5 clearance / backlash | H6 export | H7 licence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bd_warehouse` 0.4.0 | T1 M8×1.25 | ✅ +1 package | ✅ 1 + 1 | ✅ 0.0000 | ✅ 2.4 | ✅ `manufacturing_compensation` | ✅ | ✅ Apache-2.0 |
| `bd_warehouse` 0.4.0 | T2 Tr10×2 | ✅ | ✅ 1 + 1 | ✅ 0.0000 | ✅ 1.4 | ✅ same | ✅ | ✅ |
| `bd_warehouse` 0.4.0 | G1 | ✅ | ✅ 1 + 1 | ✅ 0.0001 | ✅ 0.3 | ❌ no parameter; measured backlash 0.000 mm | ✅ | ✅ |
| `py_gearworks` 0.0.25 | G1 | ✅ +1 package | ✅ 1 + 1 | ✅ 0.0000 | ✅ 0.4 | ✅ `backlash` (× module); measured 0.200 mm | ✅ | ✅ Apache-2.0 |
| `123DScrew` (commit `c54fb3e`) | T2 | ❌ a single script with no package metadata: pip cannot install it, not even from git | not run | | | ❌ tolerance is a scale factor; default flank 75°, not ISO 2904 | | ✅ MIT |

New packages are counted against a fresh environment with `requirements.txt`: `bd_materials` and
`scipy` already come with `build123d`, so each library adds only itself. Both installed together
pass `pip check` with `build123d` still at 0.13.0.

## What it says

1. `bd_warehouse` meets every hard criterion for both thread cases, with a parameter made for
   exactly this (`manufacturing_compensation`, "radial allowance for vertically printed FDM
   threads"), and it has the ISO 2904 trapezoidal sizes (`MetricTrapezoidalThread("10x2")`).
2. Its spur gears are valid and mesh at the theoretical centre distance, but with zero backlash and
   no way to ask for any: on a printer that is a pair that binds.
3. `py_gearworks` gives the backlash it is asked for (0.200 mm measured on the line of action for
   0.20 mm asked) at the nominal 37.5 mm, by thinning the teeth, and `mesh_to()` places and phases
   the pair by itself.
4. A thread only fuses into a bolt or a nut when the core or bore surface sits inside the thread's
   `interference` band (the harness uses the middle of it). A surface that coincides with the
   thread root makes OCCT return an empty or wrong solid **without an error**: the first harness run
   got a nut with 0 solids that way. This goes into the skill.

## Hypotheses

- `py_gearworks` being pre-1.0 means its API may change between releases. What would refute it:
  two releases in a row that keep `SpurGear(..., backlash=)` and `mesh_to()` as used here.
- The probe machine is Linux with Python 3.13; both libraries are pure Python, so they should behave
  the same on Windows with Python 3.14. What would refute it: the same harness failing there.

## Decision (2026-12-16)

By the rules written before measuring: **threads with `bd_warehouse`** (the only candidate that
passes T1 and T2) and **gears with `py_gearworks`** (the only candidate that passes H5 on G1;
`bd_warehouse` gears would add no package but fail a hard criterion). `123DScrew` is left out:
it cannot be installed as a package, and its profile is not the standard one. Pinning both
packages waits for the user's confirmation and `/security-review`.

**What would reopen it:** a `bd_warehouse` release with a backlash parameter (one dependency
instead of two), a `py_gearworks` release that breaks the API used here, or the harness failing
on the user's Windows / Python 3.14 environment.

## Re-check on the user's machine (2026-12-17)

The reopen condition about Windows was checked with the same harness, unchanged, in the project
`.venv` (Windows 11, Python 3.14.3, Ryzen 5 3600, both pins from `requirements.txt`, `pip check`
clean). It holds: nothing to reopen.

| Library | Case | H2 | H3 overlap (mm³) | H4 build (s) | Backlash | H6 |
| --- | --- | --- | --- | --- | --- | --- |
| `bd_warehouse` 0.4.0 | T1 M8×1.25 | ✅ | ✅ 0.0000 | ✅ 3.3 | — | ✅ |
| `bd_warehouse` 0.4.0 | T2 Tr10×2 | ✅ | ✅ 0.0000 | ✅ 2.5 | — | ✅ |
| `bd_warehouse` 0.4.0 | G1 | ✅ | ✅ 0.0001 | ✅ 0.5 | 0.000 mm | ✅ |
| `py_gearworks` 0.0.25 | G1 | ✅ | ✅ 0.0000 | ✅ 0.9 | 0.200 mm | ✅ |

One thing H2 and H3 do not catch, found on 2026-12-17: **they pass a nut with no usable thread.**
Running the skill's M8 snippet with the bore at the thread root (without `interference / 2`) and
square ends gave 1 valid solid of 165 mm³ instead of about 1,880 mm³, with 0.0000 mm³ overlap with
the bolt. A nut that is missing material cannot interfere. Part tests have to assert the volume.

## How to repeat

In a scratch environment (not the project `.venv`, until the packages are pinned):

```bash
python -m venv <scratch-venv>
<scratch-venv>/bin/pip install -r requirements.txt bd_warehouse==0.4.0 py_gearworks==0.0.25
<scratch-venv>/bin/python scripts/probes/threads-gears-library.py
```

The raw output is left in `artifacts/probes/threads-gears-library/<YYYYMMDD_HHMMSS>/`.

## Limits

- It checks geometry, not printing: whether a 0.20 mm clearance works on the A1 is for the coupons.
- One size per case: a library that fails at another size would not be caught here.
