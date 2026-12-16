---
name: threads-gears
description: Add a thread or a gear to a part. Ask what it has to do, propose printable parameters (or a better alternative, such as a heat-set insert) with the reason and source of each, wait for confirmation, then model it with bd_warehouse (threads) or py_gearworks (gears) and verify it.
---

# Threads and Gears Workflow

You are adding a thread or a gear to one part, `<piece>` (a folder under `projects/`), on a
Bambu Lab A1 (0.4 mm nozzle). If the part or the feature is not specified, list the folders and
ask. `AGENTS.md` rules apply: spec before code, docs in English, absolute dates, and a part is
done when it is printed and measured. Load the `build123d` and `fdm-part-design` skills first.

The geometry comes from libraries chosen by the probe
[`threads-gears-library`](../../../docs/probes/threads-gears-library.md): `bd_warehouse` for
threads, `py_gearworks` for gears. Never draw a thread profile or an involute by hand, and never
add another library from here.

## Steps

1. **Read, before asking anything**: `projects/<piece>/README.md` (critical measures, fits, what
   it mates with, material), `light_cad/tolerances.py`, the probe above, the
   `calibration-thread` / `calibration-gear` READMEs if they exist (measured values beat
   guesses), and `docs/print-issues.md`.
2. **Ask only what the spec does not already say** (one short list, not one question per turn):
   - Thread: what it mates with (a printed part, a metal screw or nut, a bought part), the
     nominal size if it must match hardware, how often it is screwed and unscrewed, the load (hand
     tight, clamping, carrying weight), the engaged length available, and the thread axis
     relative to the bed.
   - Gear: what it meshes with (a printed gear, a bought gear or rack: its module, teeth and
     pressure angle), the ratio or the centre distance that is fixed, the shaft (diameter, D-flat
     or key, printed or metal), the torque or load, and the space available.
   - A dimension of a real object comes from the user's calipers or a datasheet, never estimated
     from a photo.
3. **Decide whether to print it at all** (say so first if the answer is no):
   - Metric thread for a metal screw under M5, or screwed often, or clamping: propose a heat-set
     insert or a nut trap (see `x0pherl/b3dkit` in `docs/references.md`) instead of a printed
     thread. A printed M3 or M4 thread does not survive repeated use.
   - A screw that only goes in once into plastic: a pilot hole for a self-tapping screw may beat a
     modelled thread.
   - A gear that carries real torque or runs continuously: say a bought gear or a metal shaft may
     be the better answer, and let the user choose.
4. **Propose a table and WAIT.** Columns: setting, value, why, source. A value is "known" only if
   it comes from the spec, `light_cad/tolerances.py` or a probe; anything else is "guess". Add one
   line on the trade-off that matters most. Write nothing to disk until the user confirms or edits
   the table.
5. **After confirmation**:
   - Write the feature's critical measures in the README (see "What to write in the spec"), with
     the source of each value.
   - Put every value at the top of the part script as an uppercase constant with `# mm, what it is`.
     Clearances and backlash are constants too, never literals inside `build()`.
   - Model it with the snippets below; check one valid solid per block.
   - Assert the critical measures in `tests/test_<piece>.py` with `light_cad/measure.py`, and for a
     mating pair also assert no interference and the clearance or backlash (see "Verify").
   - Render (`scripts/render.py <piece>`) and read the 4 PNGs: a thread shows as a helix of edges.
   - Log in the README's AI iterations: what was asked, what was proposed, what the user changed.
6. Finish by reminding the user that a guessed clearance or backlash is only confirmed by printing:
   the `calibration-thread` / `calibration-gear` coupons, or the part itself, then `/print-issue`.

## Threads (bd_warehouse)

Judgement (general FDM practice, "guess" until a coupon or print confirms it):

- **Profile**: ISO metric (`IsoThread`) when it must take metal hardware. Trapezoidal
  (`MetricTrapezoidalThread("10x2")`, ISO 2904 sizes) for printed-to-printed threads, frequent
  use or load: wider flanks, less sensitive to clearance and layer steps.
- **Size and pitch**: pitch 1.0 mm and up prints well at 0.12 mm layers; finer pitches lose their
  shape. A printed ISO thread below M6 is a last resort.
- **Orientation**: thread axis vertical (along Z), so each turn is traced in XY. A horizontal
  thread prints oval and binds.
- **Clearance**: `manufacturing_compensation` is a radial allowance per printed part. A positive
  value moves an external thread inward and an internal one outward. Printed-to-printed: split
  the pair's clearance between both. Printed part on metal hardware: all of it on the printed
  part. It is radial: the gap on each flank is the pair's radial clearance times
  `tan(half the thread angle)`, so 0.20 mm radial is 0.115 mm per flank on ISO (60 degrees) but only
  0.054 mm on a trapezoidal (30 degrees). Never carry a clearance over from one profile to the
  other. Until `calibration-thread` is measured there is no `THREAD_CLEARANCE` in
  `light_cad/tolerances.py`: start from `CLEARANCE_SLIDE / 2` (0.1 mm) per printed part and mark
  it "guess".
- **Ends**: `end_finishes=("fade", "fade")` or `"chamfer"` so the first turn starts cleanly, plus a
  45 degree lead-in chamfer on the bore or the bolt tip. A thread that starts on the bed is closed
  by elephant foot: chamfer that end or start the thread above the first layers.
- **Layer height**: 0.12 mm for pitches up to about 2 mm (say it in the slicer table of
  `print-setup`).

Construction, with the pitfall that already cost time: the core or bore must sit **inside** the
thread's `interference` band. A body surface that coincides with the thread root makes OCCT return
an empty or wrong solid without raising an error. Always check `len(shape.solids()) == 1`.

```python
from build123d import Cylinder
from bd_warehouse.thread import IsoThread  # or MetricTrapezoidalThread("10x2", ...)

THREAD_D = 8.0  # mm, nominal major diameter (M8)
THREAD_PITCH = 1.25  # mm, pitch
THREAD_LENGTH = 12.0  # mm, threaded length
THREAD_COMP = 0.1  # mm, radial allowance per printed part (guess until calibration-thread)
NUT_OD = 16.0  # mm, outer diameter of the nut body

ext = IsoThread(THREAD_D, THREAD_PITCH, THREAD_LENGTH, external=True,
                end_finishes=("fade", "fade"), manufacturing_compensation=THREAD_COMP)
core = Cylinder(ext.root_radius - THREAD_COMP - ext.interference / 2, THREAD_LENGTH, align=None)
bolt = core.fuse(*ext.solids()).clean()

inn = IsoThread(THREAD_D, THREAD_PITCH, THREAD_LENGTH, external=False,
                end_finishes=("fade", "fade"), manufacturing_compensation=THREAD_COMP)
bore_r = inn.root_radius + THREAD_COMP + inn.interference / 2
nut = Cylinder(NUT_OD / 2, THREAD_LENGTH, align=None) - Cylinder(bore_r, THREAD_LENGTH, align=None)
nut = nut.fuse(*inn.solids()).clean()
```

## Gears (py_gearworks)

Judgement (general practice, "guess" until a coupon or print confirms it):

- **Module**: 1.5 mm and up for printed gears that carry anything; 1.0 mm is the floor with a
  0.4 mm nozzle (the tooth tips get close to `MIN_FEATURE`). To mesh with a bought gear, copy its
  module and pressure angle exactly.
- **Teeth**: 17 or more at 20 degrees avoids undercut. Fewer is possible (`py_gearworks` computes
  the undercut) but the root gets weaker: say so.
- **Pressure angle**: 20 degrees unless matching an existing gear.
- **Face width**: about 6 to 10 times the module; wider does not help if the shafts flex.
- **Orientation**: gear axis vertical, flat on the bed, so the involute is traced in XY. Chamfer
  the bottom edge of the teeth (or use elephant-foot compensation) so the first layer does not
  bind the mesh.
- **Backlash**: `backlash=` is a coefficient of the module **per gear**, and `mesh_to()` adds both
  gears' coefficients. It is measured along the line of action: the play at the pitch circle is
  that divided by `cos(pressure angle)` (0.200 is 0.213 at 20 degrees), so say which one a number
  is. Until `calibration-gear` is measured there is no `GEAR_BACKLASH`: start from 0.2 mm for the
  pair and mark it "guess".
- **Centre distance**: comes from the gears (`mesh_to()`), and the part that holds the shafts must
  match it. It is a critical measure of that part.
- **Bore**: a sliding fit on a metal shaft is `hole_diameter(d)` plus the clearance from
  `light_cad/tolerances.py`; a D-flat or a key needs its measured size from the user.
- **Helical or herringbone** run quieter and still print flat; helical pushes axially, herringbone
  does not.

```python
from build123d import Cylinder
import py_gearworks as pgw

GEAR_MODULE = 1.5  # mm, module of both gears
PINION_TEETH = 20  # teeth of the pinion
WHEEL_TEETH = 30  # teeth of the wheel
GEAR_FACE = 6.0  # mm, face width
GEAR_BACKLASH = 0.2  # mm, backlash of the pair along the line of action (guess until calibration-gear)
SHAFT_HOLE = 5.3  # mm, bore modelled for the shaft (from the spec and light_cad/tolerances.py)

coef = GEAR_BACKLASH / GEAR_MODULE / 2  # per gear, x module; mesh_to sums both
pinion = pgw.SpurGear(number_of_teeth=PINION_TEETH, module=GEAR_MODULE, height=GEAR_FACE, backlash=coef)
wheel = pgw.SpurGear(number_of_teeth=WHEEL_TEETH, module=GEAR_MODULE, height=GEAR_FACE, backlash=coef)
wheel.mesh_to(pinion)  # places and phases the wheel; pinion stays at the origin
pinion_part = pinion.build_part() - Cylinder(SHAFT_HOLE / 2, GEAR_FACE, align=None)
wheel_part = wheel.build_part()  # already at its meshing position (centre in wheel.center)
centre_distance = ((wheel.center[0] - pinion.center[0]) ** 2
                   + (wheel.center[1] - pinion.center[1]) ** 2) ** 0.5
```

## What to write in the spec

- Thread: profile and size (for example "ISO M8×1.25" or "Tr10×2"), engaged length, radial
  allowance per printed part and its source, axis relative to the bed, what it mates with.
- Gear: module, teeth, pressure angle, face width, backlash and its source, centre distance,
  outside diameter (`addendum_radius * 2`), bore and its fit.

## Verify

- One valid solid per block (`is_valid` and `len(solids()) == 1`).
- **A thread is asserted by volume.** A failed thread boolean can leave one valid solid with most
  of the material gone, and that solid also passes the no-interference check below. Assert that
  the bolt is heavier than its bare core and the nut heavier than the plain bored body, by about
  the volume of the thread (or pin the known-good volume within 1 %).
- `light_cad.measure.size` for the outside diameter, `hole_at` for a bore.
- A mating pair modelled in the same repo: assert that the intersection volume is under
  0.01 mm³ in the assembled position (a thread pair needs the nut rotated to its phase). For a
  gear pair, assert the centre distance and measure the backlash by rotating one gear each way
  until it touches. `scripts/probes/threads-gears-library.py` (`best_phase`, `gear_play`) shows
  how; copy the idea, do not import the probe.
- Helpers stay in the part script; they move to `light_cad/` only when two parts repeat them.
