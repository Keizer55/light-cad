# Modelling with Python, without a clone

For an assistant that can run Python but has no light-cad clone: write a `build123d` script, export a
STEP, check it, and bring it into the hosted service. Without the MCP, stop after "Check the file" and
give the user the STEP and the script.

If you cannot run Python, do not write a script and present it as a model: write the specification.

## Before the script

1. The user confirms the specification and its critical measures. With the MCP, save it with
   `create_draft`, so the sizes do not live only in the script.
2. Keep two kinds of size apart, in the script and in what you tell the user:
   - **Measured**: read with calipers, or given by the user.
   - **Preliminary**: a size you chose, estimated from a photo or took from a datasheet. Mark it in the
     comment. A preliminary size can shape a first model; it never becomes a measure by being modelled.
3. Choose fits and holes from [fdm-design.md](fdm-design.md).

## Environment

`build123d` 0.13 needs Python 3.12 to 3.14 (not 3.15). Use its own environment and pin the version:

```
python -m venv .venv
.venv/bin/python -m pip install "build123d==0.13.0"
```

On Windows the interpreter is `.venv/Scripts/python.exe`. If the sandbox cannot install packages, say so
and offer Claude 3D Builds or another CAD tool ([external-models.md](external-models.md)).

## A minimal design

A base and two loose pins, each a named solid, in place. The sizes are only for the example. Do not
guess function names: look them up in the documentation of the installed version.

```python
from build123d import Box, Compound, Cylinder, Pos, export_step, import_step

PIN_D = 6.0  # mm, pin diameter (measured)
SPACING = 24.0  # mm, between pin centres (preliminary: ask the user)
SLIDE = 0.2  # mm, sliding clearance per side
HOLE_EXTRA = 0.3  # mm, vertical holes print small
BASE = (44.0, 20.0, 8.0)  # mm, length, width, height
HOLE_DEPTH = 6.0  # mm
PIN_LENGTH = 16.0  # mm


def build():
    """The whole design, parts in place, one named solid for each printed part."""
    top, floor = BASE[2] / 2, BASE[2] / 2 - HOLE_DEPTH
    base, pins = Box(*BASE), []
    for x in (-SPACING / 2, SPACING / 2):
        base -= Pos(x, 0, top) * Cylinder(PIN_D / 2 + SLIDE + HOLE_EXTRA / 2, 2 * HOLE_DEPTH)
        pin = Pos(x, 0, floor + PIN_LENGTH / 2) * Cylinder(PIN_D / 2, PIN_LENGTH)
        pin.label = "pin"
        pins.append(pin)
    base.label = "base"
    return Compound(label="pin holder", children=[base, *pins])


if __name__ == "__main__":
    export_step(build(), "pin-holder.step")
    for part in import_step("pin-holder.step").children:
        size = part.bounding_box().size
        print(part.label, len(part.solids()), part.is_valid, [round(v, 2) for v in size])
```

- One closed solid for each printed part, with a short name without accents. Equal parts share a name and
  a shape.
- Parts in their real place, in mm, not laid out on the bed.
- Parameters at the top. Never a loose number inside `build()` for a critical measure.

## Check the file

Read the exported STEP again, not the shape in memory, as the example does: the names, one solid for each
part, `is_valid` true, and each size against the specification. Measure the critical distances too (hole
to hole, wall left), and tell the user which ones you did not check. This checks the model, not the fit.

## Bring it in

1. Find or create the project, then `create_step_part_link`: `role` `print` for a single part, or
   `assembly` for a design with several. Set `provisional` true while any size is preliminary.
2. Send the bytes as "Send a file by link" in [hosted-mcp.md](hosted-mcp.md) says, and compare the
   geometry in the answer with your own check.
3. For several parts, follow "Design with several parts" there: `get_assembly`, show the user what it
   suggests, make the parts, `check_clashes`, and `get_assembly` again.
4. Save the script with `create_source_link`, so the next change starts from it. For that change, edit
   the parameters and use `create_part_revision_link`: never a second part.

## If the upload fails

| What happens | Do |
| --- | --- |
| The sandbox cannot reach the host | Give the user the STEP and `page_url`: they pick the file in a browser. Do not try another host or paste the file in the chat |
| No answer, or a timeout | Look in `get_project` first: the part may be there. Only if it is not, try again |
| The file is refused | Read the reason, fix the script, export again and use the same link while `attempts_left` is above 0 |
| The link expired or was used | Look in `get_project`, then ask for a new link |
| `storage_full` | `get_storage`, and ask the user what to free |

Until the part is listed, say that it is not in Light CAD yet.
