# Hosted service and MCP

## Concepts

- **Draft**: a private specification (Markdown, reference images and models). It has no 3D model
  and no downloads. In the web UI it is under "My drafts" (`/app/#/drafts/<slug>`), never in the
  library or "My parts". A draft made with `create_draft` is marked as written over MCP.
- **Catalogue template**: a shared parametric part. `list_library` returns templates (with their
  `parameter_defs`) and your own parts.
- **Project**: a container of your parts. **Part**: your buildable copy of a template.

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

Read the resource `lightcad://guia`. If your client cannot read resources, this file and the
measure rules in `SKILL.md` cover the essentials. `lightcad://tolerances` (clearances, screw
holes, minimum walls) and `lightcad://printer` stand for the repo files a draft names. The server also offers a `new_piece` prompt.

## Specify a new part

1. `list_drafts` first, so you do not create a second draft of the same thing.
2. `create_draft` with `name`, `slug` (lowercase letters, digits, single hyphens, at most 50,
   unique per account), `purpose` (at most 4000 characters), `material` (`PLA`, `PETG`, `other`
   or `unknown`) and `measures` (at most 30; each `what`, `value`, `tolerance`, `why`). An
   unknown measure has `value` null and the tolerance you need. Estimates go in `purpose` or a
   caption, labelled as estimates, not in `measures`. Optional: `function`, `fits`,
   `orientation`, `supports`, `max_size` and `printing` (free notes). It returns `draft_url`.
3. `add_draft_reference`: `kind` `image` (JPEG, PNG or WebP, up to 10) or `model` (STL or STEP,
   up to 3), `content_base64`, `caption` (at most 200 characters). For a model also give `name`
   and `role`: `fit` (the object the part must hold) or `reference` (ideas only, do not copy its
   geometry). A whole request is at most 4 MiB, base64 included. For any real file prefer
   `create_upload_link` (same fields, no content): see "Send a file by link" below.
4. `list_draft_references` and report what is attached. `get_draft_reference` returns a file as
   base64. `edit_draft_reference` changes a caption (for a model, give `role` too).
5. Tell the user the draft is under "My drafts" and is not a part yet.

## Send a file by link

`create_upload_link` (a draft's image, up to 10 MiB, or model, up to 25 MiB) and
`create_step_part_link` (a STEP that becomes a part, up to 15 MiB) return a link that works once and
lasts 15 minutes. If your sandbox can reach the host, send the raw bytes to `upload_url` with the
given `method` and `headers`. If not, give the user `page_url` and they pick the file in a browser.
The link works like a password: give it only to the user. Then check with
`list_draft_references` or `list_library`.

## Edit a draft

Call `get_draft`, then `edit_draft` with its `revision` as `expected_revision` and only the
changed fields: `name`, `purpose`, `material`, `measures`, `function`, `fits`, `orientation`,
`supports`, `max_size`, `printing` (only the notes below the Printing table), plus an optional `note`. `measures` replaces the whole list. Section text is stored literally (Markdown
is escaped). On a revision conflict, read again, reapply your change to the new text and retry.

## From draft to part

If a template fits, use it; editing one never changes the shared original.

1. `list_library`: pick the template and read its parameter names, units and limits. With
   `bounds_declared` false, the limits are only a tenth and ten times the default.
2. `list_projects`; `create_project` if none fits.
3. `create_part` with `project_id`, `name`, `piece` (the template) and `parameters`.
4. `set_parameter` on the returned part id for later changes.

- Use parameter names exactly as in `parameter_defs` (uppercase). Any other name is refused, and
  the error gives the valid ones. A rejected name or value creates and changes nothing.
- `set_parameter` on a template id makes a new private copy each call (in "My projects"). Use it
  once, then work on the copy's id.

If no template fits, model the part as code in a core clone, or in another tool and bring its STEP
in with `create_step_part_link` ([external-models.md](external-models.md)). A model attached to a
draft is not a part and cannot be exported as one.

## Keep finished parts safe

- A part with `locked` true refuses `set_parameter`. To try a change, use `duplicate_part` (the
  copy is unlocked). Call `update_part` with `locked` false **only when the user asks**.
- Offer `locked` true (in `create_part` or `update_part`) once a part is printed and measured.
- **Ask before any delete**: `delete_draft` (permanent, references included), `delete_part`, `delete_project` (only empty, non-default projects),
  `remove_draft_reference`. Name what will be deleted. `update_project` and `update_part` rename
  or move.

## Log real prints

`log_print` records a print of a part (`part_id`) or a draft (`slug`): date, material, settings,
caliper readings, notes and the user's verdict (`fits`, `adjust` or `failed`). **Only log a print that
happened, with readings the user gave you**; never take them from the model. With `expected` and
`tolerance`, each reading answers `within_tolerance`. `list_prints` reads the log; `delete_print` needs
the user's yes.

## Export

`export_part` with `fmt` `stl` (slicer), `step` (CAD editing) or `glb` (viewing). Use
`include_base64=false` when you only need the links: it returns `download_url` and `viewer_url`.
The user must be signed in as the owner; the link exports the parameters saved when it is opened,
not a snapshot. Never add credentials to a link. State material and orientation assumptions.
`block` exports one block of an assembly; without it, `stl` and `step` merge them all.

## Strength

`prepare_strength_study` prepares a study of one block for FEAther, an external finite element app.
**It calculates nothing**: never report a stress or a safety factor from it. If it answers
`choose_block`, ask which one. Ask the user every item in `questions`, assume none, then give them
the STL link, the FEAther link and the steps. They run the study and read the result, which is an
uncertified estimate; a part that can hurt someone needs a physical test with margin.

## When a write fails or times out

Read the current state (`list_library`, `list_drafts`, `get_draft`,
`list_draft_references`) **before retrying**: the first request may have completed.
