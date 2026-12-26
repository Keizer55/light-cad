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

**(b) Your own Python.** `build123d.import_step` loads a STEP to measure it, as above; the clone's scripts
are not there. For a file you made yourself, see [python-step.md](python-step.md).

**(c) The hosted MCP.** You can attach it to a draft with `add_draft_reference` (`kind`
`model`). The service checks that it looks like an STL or STEP. For an STL,
`list_draft_references` then shows its bounding box and triangle count; for a STEP, no geometry is
read. Attaching does **not** analyse it (no fit or printability check) and does **not** make it a
part. To make a STEP a private part, use `create_step_part_link`: it answers the size, volume and
validity of each solid, which you compare with the critical measures. Holes and distances between
faces are not measured. The part can be viewed, exported, locked and logged, but has no parameters.

**(d) None of these.** You cannot check it. Ask the user to open it in their CAD program or slicer and
report the overall size and the critical dimensions, then compare those numbers with the
specification and say they are the user's readings.

## Working with Claude 3D Builds

1. Write the draft first, with the critical measures. `get_design_brief` (or "Copy brief for Claude
   3D Builds" on the draft's page) turns it into a brief, with `open_questions`. Ask the user those
   questions before designing.
2. Design from that brief in 3D Builds. If a size changes there, change it in the draft too, or the two
   drift apart.
3. Export a STEP with a clear name for each piece. Meshes are left out of it, and so are the
   parameters. For one part, leave out objects that are only there to check the fit. For several parts,
   export the whole design in place; reference objects may stay, marked `reference` later.
4. Bring it in with `create_step_part_link` and compare its geometry with the draft. For several parts
   follow "Design with several parts" in [hosted-mcp.md](hosted-mcp.md).
   Claude can send the file itself only if the user allows the domain `lightcad.eu` in Claude (Settings
   > Capabilities); otherwise give them `page_url`.
5. Save the script that made it with `create_source_link`, so a later version keeps its parameters.
6. After printing, `log_print` with the caliper readings. Its stress tests and fits are estimates
   until then.

## Report

List each critical measure with the expected value, what was found, how, and "not checked" for
the rest. Suggest a fit coupon ([fdm-design.md](fdm-design.md)) before the full print.
