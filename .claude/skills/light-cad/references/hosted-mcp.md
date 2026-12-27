# Hosted service and MCP

The order of work and what to be careful with. Each tool's own description has its fields and limits:
read it there, and trust it over this file if they differ.

## Concepts

- **Draft**: a private specification (Markdown, reference images and models). It has no 3D model
  and no downloads. In the web UI it is under "My drafts" (`/app/#/drafts/<slug>`), never in the
  library or "My parts". A draft made with `create_draft` is marked as written over MCP.
- **Catalogue template**: a shared parametric part. `list_library` returns templates (with their
  `parameter_defs`) and your own parts.
- **Project**: a container of your parts (`list_projects` counts them, `get_project` reads them). It can link one draft (`draft_slug`), which is then its
  specification: description, photos and measures; the design's address (`design_url`)
  and the chat where it is designed (`conversation_url`: ask the user for it, never make one up).
- **Part**: your copy of a template, or a model made from a STEP. It has `quantity`, `role` (`print`,
  `buy`, `reference` or `assembly`), `material`, `print_settings` and `provisional` (a size it depends
  on is not measured yet; `provisional_reasons` says what is left to check, and the user decides
  when to remove the mark). `colors` splits the quantity (8 white, 8 grey) and must add up to it;
  `colors_total` appears when a later change of quantity left them apart. Put all this there, never
  in the name or the notes.
- **Stock**: hardware (fasteners, inserts, magnets, connectors, bearings, electronics, other) and
  filaments the user already has on hand, visible under "Stock" (`/app/#/stock`). Check it before
  choosing bought hardware or filament material/colours.
- **Revision**: one version of a STEP part. **Assembly**: the STEP part that holds the whole design in
  place, one per group and one for the project.
- **Group**: a subassembly of a project (a box, a gauge), with its own quantities, assembly and draft
  (`draft_slug`). A part used in two groups is one part, in both.
- **Print bed**: a stored 3MF of a project with the parts and revisions it holds. Each **plate** has
  its mark (to print, `hold`, `printed`) and its pauses.

## Connect

- Endpoint: `https://lightcad.eu/mcp/` (keep the trailing slash), Streamable HTTP.
- Access is by invitation; each account sees only its own data plus the shared catalogue.
- **OAuth**, for clients that support it: add the URL, sign in and approve in the browser. No key.
- **Personal key**: the user creates it on the web under "My account", it is shown once and
  expires after 90 days. The client sends `Authorization: Bearer <key>` or `X-API-Key: <key>`.
- **Never ask for a key in the chat.** The user puts it in the client's own configuration; it
  never goes into a repository, a draft, a link or a log. Example shape (field names vary):

```json
{"mcpServers": {"light-cad": {"type": "http", "url": "https://lightcad.eu/mcp/",
  "headers": {"Authorization": "Bearer YOUR_KEY"}}}}
```

A 401 means the key or grant is missing, expired or revoked.

## Before designing

Read the resource `lightcad://guide`. If your client cannot read resources, this file and the
measure rules in `SKILL.md` cover the essentials. `lightcad://tolerances` (clearances, screw
holes, minimum walls), `lightcad://printer` and `lightcad://stock` (available hardware and
filament) stand for the repo files a draft names. The server also offers a `new_piece` prompt.

## Stock (hardware and filament)

1. Before choosing fasteners, inserts, magnets, connectors, bearings, electronics, or filament
   material/colours, call `list_stock` (filters: `kind`, `category`, `material`, `query`,
   `include_out`, `include_retired`) or read `lightcad://stock`.
2. Prefer items with status `in_stock`; mention when an item is `low`. `measured: true` means
   caliper-checked dimensions; `measured: false` means nominal or datasheet values (never present
   nominal measures as verified).
3. `save_stock_items` creates items without `id` or partially updates items with `id` (1 to 30
   per call, all or none). `kind` cannot change after creation. Confirm the list with the user
   before writing.
4. `delete_stock_item` deletes permanently: ask the user first, or use `save_stock_items` with
   `retired: true` to hide obsolete items while keeping history.
5. `get_design_brief` notes when stock exists (counts and active categories/materials only, not
   individual items), so call `list_stock` for the details.

## Specify a new part

1. `list_drafts` first, so you do not create a second draft of the same thing.
2. `create_draft` with its `measures` (each `what`, `value`, `tolerance`, `why`). An
   unknown measure has `value` null and the tolerance you need. Estimates go in `purpose` or a
   caption, labelled as estimates, not in `measures`. It returns `draft_url`.
3. Attach images and models with `create_upload_link` (see "Send a file by link" below);
   `add_draft_reference` takes only small files, inside the call. A model's `role` is `fit` (the object
   the part must hold) or `reference` (ideas only, do not copy its geometry).
4. `list_draft_references` and report what is attached. `get_draft_reference` returns a file as
   base64. `edit_draft_reference` changes a caption (for a model, give `role` too). An image can
   have an `image_type` (`sketch`, `photo`, `render`, `bed`, `drawing`, `reference`) and `current` true when it
   shows the design as it is now.
5. Tell the user the draft is under "My drafts" and is not a part yet.

## Send a file by link

Each of these returns a link that works once and lasts 15 minutes:

- `create_upload_link`: a draft's image (up to 10 MiB) or model (up to 25 MiB).
- `create_step_part_link`: a STEP that becomes a part (up to 15 MiB).
- `create_part_revision_link`: a new version of a STEP part.
- `create_source_link`: the script that generated a revision (up to 200 KB). Use it for a file on disk,
  so nothing is retyped; `set_part_source` takes short text. The server never runs it.
- `create_bed_link`: the 3MF of a print bed (up to 40 MiB).

An account can make 100 upload links per hour; the refusal says how many minutes to wait.

If your sandbox can reach the host, send the raw bytes to `upload_url` with the
given `method` and `headers`. If not, give the user `page_url` and they pick the file in a browser.
The link works like a password: give it only to the user. Then check with
`list_draft_references` or `get_project`. A refused file gives the reason and `attempts_left`: fix the
file and use the same link again. On `storage_full`, call `get_storage`, propose which old revisions to
free, and only after a clear yes call `delete_revision_models`: the history stays, the files do not come back.
To read a large file, use `create_download_link`.

## Design with several parts

1. `create_project` with `draft_slug` and `design_url`.
2. Export **one** STEP of the whole design, parts in place and named, and send it with
   `create_step_part_link` and `role` `assembly`.
   Name the pieces without accents: some CAD libraries damage them in the file.
3. `get_assembly`: one entry per `shape` (equal pieces), with `count`, `linked`, `undecided`,
   `suggested_part_id` and `mirrored` (pieces that may be the other hand). `detail="blocks"` lists each
   piece. **Show the user the suggestions and the possible mirror images before you link anything.**
4. `create_parts_from_assembly` makes up to 30 missing parts at once, all or none
   (`create_part_from_assembly` makes one): each links the undecided blocks of its shape and sets the
   quantity. `assign_assembly_parts` links to parts that exist, or marks `buy` or `reference`: give
   `shape` to do all equal pieces in one item, or `block` for a single one. A shape never changes a block
   already decided in another way; those come back in `kept`. `accept_suggestions` links the suggested
   parts, only after the user agreed.
5. `check_clashes`: tell the user which pieces run into each other. It may be meant (a nut in its
   pocket), and it does not check gaps.
6. `get_assembly` again and report its `checks`: undecided blocks, quantities that differ, parts newer
   than the assembly (`outdated`) and parts with no block (`missing`).

**Several things in one design** (two boxes and the gauge that sets them): `create_group` for each, if they
share sizes, parts or use; otherwise another project. Send one assembly per group and pass `group_id` to
the link and to the assembly tools. `set_group_part` puts a part in a group with its quantity there (0 takes
it out); the total of the part is the sum. `delete_group` keeps the parts; ask before it.

**When a part changes, never make a new part**: use `create_part_revision_link` with the `reason` and the
current number as `expected_revision`. The part keeps its id and its prints, and the answer gives the
change in size and volume. Then send a new revision of the assembly too: it is not rebuilt from the
parts. When several change, send the assembly first and pass its `links.lost` to
`revise_parts_from_assembly`: no separate upload for each part. `list_part_revisions` shows the history; `restore_part_revision` brings an old version back as a
new one.

## Edit a draft

Call `get_draft`, then `edit_draft` with its `revision` as `expected_revision` and only the
changed fields. `measures` replaces the whole list. Section text is stored literally (Markdown
is escaped). The answer has the rows that changed and `measures_without_part`: ask which part depends
on each and link it with `set_part_measures` and `add` true. On a revision conflict, read again, reapply your change to the new text and retry.

## From draft to part

If a template fits, use it; editing one never changes the shared original.

1. `list_library`: pick the template and read its parameter names, units and limits. With
   `bounds_declared` false, the limits are only a tenth and ten times the default.
2. `list_projects`; `create_project` if none fits.
3. `create_part` with `project_id`, `name`, `piece` (the template) and `parameters`.
4. `set_parameter` on the returned part id for later changes.

- Use parameter names exactly as in `parameter_defs` (uppercase). Any other name is refused, and
  the error gives the valid ones. A rejected name or value creates and changes nothing.
- `set_parameter` on a template id makes a new private copy each call (in "Unsorted parts"). Use it
  once, then work on the copy's id.

If no template fits, model the part as code in a core clone or with your own Python
([python-step.md](python-step.md)), or in another tool and bring its STEP
in with `create_step_part_link` ([external-models.md](external-models.md)). A model attached to a
draft is not a part and cannot be exported as one.

## Keep finished parts safe

- A part with `locked` true refuses `set_parameter`. To try a change, use `duplicate_part` (the
  copy is unlocked). Call `update_part` with `locked` false **only when the user asks**.
- Offer `locked` true (in `create_part` or `update_part`) once a part is printed and measured.
- **Ask before any delete**: `delete_draft` (permanent, references included), `delete_part`, `delete_bed`, `delete_project` (only empty, non-default projects),
  `remove_draft_reference`. Name what will be deleted. `update_project` and `update_part` rename
  or move.

## Print beds and pauses

1. `create_bed_link` stores the 3MF with the parts and units on it. `list_beds` marks as `stale` a bed
   with a part that changed since: tell the user.
2. **A pause** (to drop in magnets or nuts) belongs to a plate: `update_bed` with `pauses`, each with
   `layer`, `height_mm` or both, as the slicer shows them, and a `reason`. Never work one out from the
   other. The list replaces all the pauses of that plate.
3. **Light CAD does not put the pause in the 3MF.** `in_file` says whether the file holds it: when it is
   false or null, tell the user to add it in the slicer before printing. `create_download_link` for a bed
   gives a `warning`: pass it on. `review` means the file changed since: check the layer again.
4. `plate_status` marks a plate only as the user says. It does not log a print, and a stored bed was not
   sliced or checked.

## Log real prints

`log_print` records a print of a part (`part_id`) or a draft (`slug`): date, material, settings,
`units`, caliper readings, notes and the user's verdict (`fits`, `adjust`, `failed`, or `untested` when
they printed it and have not tried it; `set_print_result` adds the verdict later). **Only log a print that
happened, with readings the user gave you**; never take them from the model. With `expected` and
`tolerance`, each reading answers `within_tolerance`. It keeps the part's revision, so `printed_units` counts only prints of the current
shape that fit or are still untested; the part stays provisional until one fits. `list_prints` reads the log; `delete_print` needs
the user's yes.

## Export

`export_part` with `fmt` `stl` (slicer), `step` (CAD editing) or `glb` (viewing). Use
`include_base64=false` when you only need the links: it returns `download_url` and `viewer_url`.
The user must be signed in as the owner; the link exports the parameters saved when it is opened,
not a snapshot. Never add credentials to a link. State material and orientation assumptions.
`block` exports one block of an assembly; without it, `stl` and `step` merge them all.

To look at a part yourself, `view_part` gives a picture (seven views, or cut by a section) and `get_print_facts` the
contact and overhang areas of its mesh. Neither is a check of fit or strength.

## Strength

`prepare_strength_study` prepares a study of one block for FEAther, an external finite element app.
**It calculates nothing**: never report a stress or a safety factor from it. If it answers
`choose_block`, ask which one. Ask the user every item in `questions`, assume none, then give them
the STL link, the FEAther link and the steps. They run the study and read the result, which is an
uncertified estimate; a part that can hurt someone needs a physical test with margin.

## When a write fails or times out

Read the current state (`list_library`, `list_drafts`, `get_draft`,
`list_draft_references`) **before retrying**: the first request may have completed.
