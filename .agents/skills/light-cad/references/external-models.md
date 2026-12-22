# Models made elsewhere

An STL or STEP from any other tool (a CAD program, a text-to-CAD service, Claude 3D Builds) is a
candidate, not a verified part. The rules in `SKILL.md` still apply: its sizes are not the user's
measures, and only a printed and measured part is done.

## Format

- **Prefer STEP** for checking: it keeps exact surfaces and its units.
- **STL has no unit** and is a triangle mesh. It is read as mm; it may be in inches or metres, or
  a noisy scan. Confirm one size the user knows before trusting any other.
- A downloaded model may not match the user's object, and may not be theirs to copy.

## What can be checked

**(a) Core clone.** Run `scripts/model_views.py` on the file (command in
[core-repo.md](core-repo.md)): it prints the bounding box, adds the triangle count for an STL
and writes four views; look at all of them. For a STEP, `build123d.import_step` loads the shape so
you can measure sections and distances against the critical measures. For an STL,
`light_cad.refmodel.read_stl` gives the triangles. Part tools such as `scripts/print_facts.py`
take a part folder, not a loose file. There is no automatic pass or fail check for an outside file.

**(b) Hosted MCP only.** You can attach it to a draft with `add_draft_reference` (`kind`
`model`). The service checks that it looks like an STL or STEP. For an STL,
`list_draft_references` then shows its bounding box and triangle count; for a STEP, no geometry is
read. Attaching does **not** analyse it (no fit or printability check) and does **not** make it a
part. A request is limited to 4 MiB: see [hosted-mcp.md](hosted-mcp.md) for bigger files.

**(c) Neither.** You cannot check it. Ask the user to open it in their CAD program or slicer and
report the overall size and the critical dimensions, then compare those numbers with the
specification and say they are the user's readings.

## Report

List each critical measure with the expected value, what was found, how, and "not checked" for
the rest. Suggest a fit coupon ([fdm-design.md](fdm-design.md)) before the full print.
