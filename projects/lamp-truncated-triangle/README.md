# Truncated-triangle lamp

> Table lamp in three stacked blocks, with an E27 socket on a cable inside. The middle body is
> translucent PLA so that the light shows.

| | |
| --- | --- |
| **Status** | 🚧 model v2 made on 2026-10-26 (lower plate, wider footprint and the bulb measures from your sketch; it builds and passes the tests); pending your review and printing. The v1 of 2026-10-25 stays in the git history |
| **Design** | AI (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Sketch

[`boceto.jpg`](boceto.jpg): hand drawing with the lamp in three blocks (5 + 10 + 5 cm), the cable
coming out of the bottom block and the footprint, a truncated equilateral triangle.

Photos of the real socket, which is what has to be held:

- [`foto-casquillo-rosca.jpg`](foto-casquillo-rosca.jpg): the socket with its fine thread at the
  end of the cable and the knurled nut that screws onto it.
- [`foto-casquillo-regla.jpg`](foto-casquillo-regla.jpg): the socket next to a ruler.
- [`foto-bombilla-casquillo-regla.jpg`](foto-bombilla-casquillo-regla.jpg) (2026-10-26): the bulb
  already screwed into the socket, next to a ruler.
- [`boceto-bombilla-casquillo-cotas.jpg`](boceto-bombilla-casquillo-cotas.jpg) (2026-10-26): your
  dimensions of that same piece: bulb 9 cm, socket 6 cm, nut 2 cm, socket 4 cm in diameter and
  the globe of the bulb with a vertical dimension that reads "6 cm".
- Listing reference (E27 cord set without bulb, 180 cm cable): listing images were removed on
  2026-12-06 ahead of making the repo public (seller copyright); the figures kept below come from
  those notes and your own photos/sketch.

Key to the status of each datum: ✅ you gave it, it is in the sketch or can be seen in your photos ·
⚠️ it comes from the listing, a photo or an estimate, and is not measured with calipers · ❓ missing.

## Specification

### Function

Three blocks that stack, plus a loose **plate** inside the bottom one. The plate holds the E27
socket; the **bottom** block carries the plate and lets the cable out. The
**middle** one surrounds the bulb and is translucent. The **top** one closes the lamp and lets the
heat out through slots. It is switched on with the switch on the cable.

### Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why it is critical | Status |
| --- | --- | --- | --- | --- |
| Bottom block height | 50 (same as the top block) | ± 0.5 (proposal) | Proportion of the lamp; the plate stays at 38, so 12 mm of the socket are hidden | ✅ you (2026-12-08), ✅ sketch |
| Middle block height | 166 (150 in view + 8 inside each neighbour; in view: socket 48 + bulb 90 + 12 of air) | ± 0.5 (proposal) | Printed length of the tube; the whole bulb sits in the part in view | ❓ follows from the others (the sketch said 100) |
| Top block height | 50 | ± 0.5 (proposal) | Closes the lamp and carries the slots | ✅ sketch |
| Total height | 250 | | Bottom 50 + tube in view 150 + top 50 | ⚠️ depends on the bulb and the socket |
| Long side of the footprint (×3) | 110 (the sketch said 90; v1, 100) | ± 0.5 (proposal) | More separation between the bulb and the wall | ✅ you ("wider"), ❓ value my proposal |
| Side of each corner cut (×3) | 30 | ± 0.5 (proposal) | Shape of the footprint | ✅ you |
| Wall of the opaque blocks | 2 | | Holds up the lamp | ✅ you |
| Wall of the middle tube (translucent) | 1.2 (`MIDDLE_WALL`; was 2 until 2026-12-09) | | Thinner so that more light goes through; 3 perimeters of 0.4 | ❓ my proposal, to be checked on the print |
| Socket thread, the one that goes through the plate | Ø 10 | hole at `hole_diameter(10)` = 10.3 | The socket is pinched between its body and the nut | ✅ you, ✅ photo |
| Knurled nut, outside diameter | 14 | | Space under the plate and the cable slot | ✅ you, ✅ photo |
| Knurled nut, length | 20 | | How much space has to be left under the plate | ✅ you |
| Free thread above the body | ≈ 15 | | Maximum plate thickness plus what the nut bites | ⚠️ photo |
| Skirt of the bottom and top blocks around the tube | 1.2 (`MIN_WALL`), 8 deep | | Hides the joint and holds the tube | ❓ my proposal |
| Plate thickness | 4 | (proposal) | Less than the free thread, and holds the socket and the bulb | ❓ my proposal |
| Socket length (from the mouth to the dome) | 60 | | Height it takes up inside the lamp | ✅ sketch 2026-10-26; the old photo gave 70 and the new one 62–66 |
| Socket body diameter | 40 | | Space where it sits | ✅ sketch 2026-10-26; the listing said 38 |
| Bulb outside the socket | 90 | | Height of the middle block | ✅ you, confirmed on 2026-10-26 (the photo with a ruler made it look longer) |
| Width of the bulb globe | 60 | | Air between the globe and the wall | ✅ you, confirmed on 2026-10-26 (the listing said A70 and the photo makes it look wider) |
| Bulb: power | 15 W (listing) | | Heat | ❓ look at the label of the real bulb |

The footprint is a hexagon with alternating sides of 110 and 30 mm. It is equivalent to a triangle
of 170 mm side with the corners cut by 30 mm. The largest circle that fits inside measures about
98.1 mm; the tube sits 1.3 mm inside the footprint and has a 2 mm wall, so about 91.5 mm are usable,
that is, about 16 mm of air on each side of a 60 mm globe.

### Bulb screwed into the socket (2026-10-26)

Your sketch and the photo with a ruler do not quite agree. The photo cannot be read exactly: the
ruler is on the table and the bulb closer to the camera, so 5–10 % of magnification has to be
added to those dimensions. That is why they are given as a range.

| Measure (mm) | Your sketch | Photo with ruler (range) | Previous README |
| --- | --- | --- | --- |
| Bulb outside the socket | 90 (confirmed) | 100–108 | ≈ 105–110 ⚠️ |
| Width of the globe | 60 (confirmed) | 67–72 | 70 (A70, listing) |
| Socket body, from the mouth to the dome | 60 | 62–66 | ≈ 70 ⚠️ |
| Knurled nut | 20 | 18–19 | 20 ✅ |
| Socket diameter | 40 | 36–39 | 38 ⚠️ |

The v2 is designed with the dimensions of your sketch (decided on 2026-10-26). The width of the
globe (60) and the bulb outside the socket (90) were confirmed by you: the photo made them look
larger because the bulb is closer to the camera than the ruler.

### Proposed layout (to be confirmed)

- The bottom block is a **shell open on both sides** with a **ledge** inside, and a **loose plate**
  rests on it, with its top face 38 mm from the floor (two pieces since 2026-12-08). The socket
  rests on the plate by its dome, with its Ø 10 thread going down through it, and the knurled nut is
  tightened from below. No thread has to be printed.
- The nut is already on the cable: it is unscrewed and slid, so the plug does not have to go
  through any hole. It is 20 mm long and Ø 14.
- **Socket sunk into the bottom block**: the plate goes down only as far as needed to house the nut
  (20) and let the cable turn towards the cut (14 below the nut), plus the 4 mm of plate: it ends
  up at 38 mm. The bottom block is as tall as the top one (50, asked on 2026-12-08), so only
  12 mm of the socket are inside it (`SOCKET_SINK`) and 48 mm show through the translucent block.
- **Assembly** (the moulded plug does not fit through the plate hole): slide the cable into the
  slit of the plate, seat the socket and tighten the nut with everything outside the lamp; drop the
  plug through the shell from above; lower the plate onto the ledge; push the cable up into the
  notch of the bottom edge.
- **Cable exit**: a notch 8 mm wide and 12 mm tall in the bottom edge of the front face. The plate
  has an 8 mm slit from its front edge to the hole.
- **Middle block, a plain tube** (since 2026-12-08): inset 1.3 mm from the footprint, it goes 8 mm
  into the bottom and top blocks, behind their skirt, and rests on a seat with a 45° side. Nothing
  opaque reaches behind the 150 mm in view, which span 48 mm of socket, the bulb (90) and 12 of air.
- **Ventilation**: vertical slots in the faces of the top block, in the upper part. Starting
  proposal: 3 mm wide, number and length to be decided when seeing the render.

### Fits

| With what | Type | Clearance (`light_cad/tolerances.py`) |
| --- | --- | --- |
| Tube inside the skirt of the bottom block | Press (first version) | `CLEARANCE_PRESS` (0.1 per side) |
| Tube inside the skirt of the top block | Press (first version) | `CLEARANCE_PRESS` (0.1 per side) |
| Loose plate with the tube seat it passes through | Loose: the plate goes down by hand | `CLEARANCE_LOOSE` (0.4 per side) |
| Ø 10 thread of the socket with the plate | Through hole, the nut tightens | `hole_diameter(10)` |
| Cable, with the plug already moulded | Notch in the bottom edge and slit in the plate | ❓ width = cable diameter + clearance |

**Before printing the lamp, print the fit sample**
a fit sample (2026-10-30, kept out of this repo): two short rings with the same
footprint, skirt, seat and tube, built with the functions of this `part.py`. It tells whether the
tube goes in by hand with `CLEARANCE_PRESS` and how much clearance the printer really leaves, in a fraction
of the time it takes to print a block.

### Printing

| | |
| --- | --- |
| **Printer** | Bambu Lab A1, volume 256 × 256 × 256 mm, 0.4 mm nozzle, Bambu Studio |
| **Material** | PLA. The middle block, translucent PLA |
| **Orientation** | Middle: standing, as in the assembly. Top: upside down (the roof on the bed), with the skirt upwards. Bottom: standing. Plate: flat |
| **Supports** | None expected: the ledges and seats have a 45° side (not printed yet) |
| **Maximum size** | It fits: the 140 × 121 mm footprint and the tallest block (the middle, 166 mm) are within 256 mm |

### Constraints and notes

- **LED bulb only.** The slots of the top block let the heat out.
- **Space for the bulb.** The socket rests on the plate, at 38 mm, and its mouth is at 98, 48 mm
  above the top edge of the bottom block. The bulb sticks out 90, so the tip reaches 188; with 12 mm of
  air the part in view ends at 200 and the lamp measures **250 mm**. These are the dimensions of your sketch: they are replaced by measuring with
  calipers. The 60 mm globe fits in the footprint with about 16 mm of air on each side.
- **Heat.** I do not know the power of the real bulb (the listing said 15 W, for an A70): in a
  closed box it is the most delicate part of the design, because PLA softens at around 55–60 °C.
  There are slots and air at the sides, but a lower-power bulb (about 9 W or less) or PETG is
  advisable. It has to be tried switched on and the lamp body touched after 15–20 minutes before
  leaving it alone.
- Mains current is carried by the commercial socket; the blocks only hold it. The cable must not
  end up pulling on the socket: the notch of the block guides it.

## Model v2

`part.py` generates the three blocks and the plate separately (STL and STEP in `exports/`, which does not go to
git) and the assembled set. Heights: 50 + 150 + 50 = 250 mm, footprint with long side 110 and cut
30. The heights come from the measures of the socket and the bulb (`SOCKET_LENGTH`, `BULB_OUT`,
`NUT_LENGTH`...), and `tests/test_lamp_truncated_triangle.py` checks that the tip stays inside the
translucent block, that the nut fits under the plate above the notch, that the plate drops in from above and rests on
the ledge, that the globe has
at least 15 mm of air and that the shell leaves room for the socket.

Details that I decided myself to have a first model, and that are changed with a number in
`part.py`:

| Detail | Value (mm) | Parameter |
| --- | --- | --- |
| Press joint | Skirt 1.2 thick, tube goes 8 in, clearance 0.1 per side | `SKIRT`, `JOINT_DEPTH`, `CLEARANCE_PRESS` |
| Plate thickness | 4 | `PLATE` |
| Air above the tip of the bulb | 12 | `AIR_ABOVE_BULB` |
| Space under the nut for the cable to turn | 14 | `CABLE_DROP` |
| Cable exit | Notch 8 wide and 12 tall in the bottom edge of the front face; 8 wide slit in the plate | `CABLE_SLOT_WIDTH`, `CABLE_SLOT_HEIGHT` |
| Ledge under the plate | 5 from the wall, 1 flat edge, 45° underside | `LEDGE_WIDTH`, `LEDGE_FLAT` |
| Socket hidden in the bottom block | 12 of 60 (follows from the block height) | `SOCKET_SINK` |
| Ventilation slots | 5 per long face (15 in total), 3 × 30, 14 mm from the edge of the top block | `SLOT_*` |
| Roof of the top block | 3 | `ROOF` |

Both joints are the same: the plain tube goes inside the skirt of the opaque block and rests on a
seat. The step of 1.3 mm between the tube and the opaque blocks is visible, on purpose.

### Things to check on the print

- The plate only rests on the ledge: it is not clipped. See that it does not rock or rotate with the
  socket and the bulb on it.
- Ledges and seats are meant to print without supports (45°). Not printed yet.
- Lit, against the light: that no frame shows behind the tube and how the 1.3 mm step looks.

## Assembly illustration

[`ilustracion/compuerta.mjs`](ilustracion/compuerta.mjs) draws the before and after of the bottom block (one piece that could not be assembled, then shell and loose plate) (`artifacts/anatomy/lamp-truncated-triangle/antes-despues.html`).

[`ilustracion/build.mjs`](ilustracion/build.mjs) generates an interactive page (`artifacts/anatomy/lamp-truncated-triangle/lamp.html`, not in git) with the assembled lamp and the eight assembly steps, on dark and light backgrounds, to show it to colleagues. It is drawn from the measures of this specification, not from the CAD, and what is estimated (⚠️) or proposed (❓) is marked as provisional on the page itself. It is regenerated with `node projects/lamp-truncated-triangle/ilustracion/build.mjs` (needs the `anatomy` skill: `npx skills experimental_install`).

## Open questions

1. **Review the renders** (`python scripts\render.py lamp-truncated-triangle`, or the viewer with
   `scripts\view.py lamp-truncated-triangle`): shape of the footprint, the slots and the cable
   slot.
2. **Real width of the cable and size of the plug** with calipers: slit and notch are 8 mm, an
   assumption; the plug has to pass through the ledge opening (about 84 mm across).
3. ✅ **Bulb outside the socket and width of the globe**: confirmed on 2026-10-26, 90 and 60 mm.
   The photo with a ruler gave a little more because the bulb was closer to the camera.
4. **5 W bulb**: will you buy it? It reduces the heat and stops being a problem for PLA.
5. ✅ **The plug did not fit through the hole in the plate** (detected on 2026-10-26 when drawing the assembly): the socket is lowered from above and its cable runs right next to the thread, so the moulded plug would have had to go through the Ø10.3 hole before the thread. The v2 opens an 8 mm cut from the front wall to the hole: the cable enters from the side and the socket is lowered afterwards (that cut is gone since 2026-12-08, see item 10).
6. ✅ **The tip of the bulb was in the opaque block** (detected on 2026-10-26): with the A70 bulb the globe fell straddling the translucent block and the top one. The v2 solves it with the measures of your sketch: the tip reaches 188 and the middle block ends at 200.
7. **The socket rests by its dome** (seen in the photo with a ruler): the body ends in a dome, not in a flat base, so on the plate only the neck of the thread touches and the nut tightens it against it. The model does not make a seat for the dome. If when printing the socket wobbles or tilts, the plate will get a conical seat, which would also lower it another 10–12 mm.
8. **Cable turn under the nut**: I leave 14 mm between the bottom of the nut and the floor of the block so that the cable (Ø6, an assumption) turns towards the slot. Try it with the real cable: if it does not turn well, `CABLE_DROP` goes up and the bottom block grows by the same amount.
9. **Fit sample** (2026-10-30): print and measure the fit sample (not in this repo) before the blocks.
   If the real clearance does not give a press fit, `CLEARANCE_PRESS` is changed with the probe
   `fit-calibration` and the three blocks come out corrected on their own.

10. ✅ **The one-piece bottom block could not be assembled** (found on 2026-12-08 on your question): the
   wall closed above the cable cut since #10, so the cable could not get in. Solved with the loose
   plate; it replaces items 5 and 8 where they talk about the cut.

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |

## AI iterations

Log for the probe `docs/probes/ai-cad-workflow.md`. One row each time the script had to be
corrected.

| # | What was asked or corrected | What was wrong | Human minutes |
| --- | --- | --- | --- |
| 1 | Specification from the sketch and the photos of the socket | Data on the socket was missing (thread, measures) and the shape of the joint | |
| 2 | Correct the specification with the photos of the thread and the nut | I had wrongly discarded the nut from below: the nut is already on the cable | |
| 3 | Include the basic bulb, the slots and the measures of the socket | The A60 bulb does not fit with the heights of the sketch; the Ø 14 was the nut, not a thread | |
| 4 | Fix the A70 bulb (Ø 70 × 130, 15 W) | With it the lamp measures ≈ 245 mm, not 200; 15 W is a lot of heat for PLA in a closed box | |
| 5 | Larger footprint, 20 mm nut, 2 mm wall, Bambu A1 | Lengthening the top block left the globe of the bulb in an opaque block: the extra height goes to the middle block | |
| 6 | First `part.py` model with the three blocks | It built first time and passed the tests; not printed yet. Foreseen from the design: the lip melds with the wall (with the 0.1 mm clearance alone, it would be loose) and the plate may need supports | |
| 7 | Measures of the bulb screwed in (sketch and photo with ruler); lower the socket and widen the footprint | The dimensions of the sketch and of the photo differ by up to 10 % and the sketch gives a smaller bulb than the one in the listing (A70): it was redesigned with those of the sketch. The v1 left the tip in the opaque block | |
| 8 | Model v2: plate at 38 mm, middle block of 162, footprint with side 110 | The heights now come from the measures of the socket and the bulb, with tests; in the v1 they were parameters independent of what they house | |
| 9 | Cable entry from the side (option 1): vertical cut in the front wall, channel through the plate to the hole and a gap in the lip | The v1 and the initial v2 required passing the plug through a Ø10.3 hole: it was not seen until the assembly was drawn | |
| 10 | The socket, hidden in the bottom block: the shell goes up to the mouth of the socket and the joint with the translucent block goes up with it (98 + 102 + 50) | The bulb was high relative to the translucent block and the black socket could be seen inside; now the bottom block hides it and the bulb sits centred | |
| 11 | Bottom block as tall as the top one (50), for proportion | Nothing failed: change of taste. It undoes part of #10: 48 mm of the socket are again inside the translucent block | |
| 12 | How does the socket go in? Bottom block split into shell and loose plate | Since #10 the assembly was impossible: closed wall above the cable cut. No test checked the assembly; found by the user looking at the slicer | |
| 13 | Frames visible behind the translucent block: joint turned inside out (plain inset tube inside the skirts of the opaque blocks) | The lips of the opaque blocks reached 8 mm behind the translucent wall and would have shown when lit; seen by the user in the viewer | |
| 14 | Thinner translucent tube: 1.2 mm instead of 2 (`MIDDLE_WALL`), to let more light through (2026-12-09) | Nothing failed. The seat opening and the plate edge followed the tube's inner face, so they now use `MIDDLE_WALL`; not printed yet, the light and the press fit with the thinner wall are unknown | |
