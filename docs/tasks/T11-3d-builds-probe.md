# T11 · Claude 3D Builds as a candidate in the `ai-cad-workflow` probe

Claude 3D Builds (beta, 2026-12-21) designs parts in chat and exports STEP, STL and 3MF. It belongs
in the comparison of `docs/probes/ai-cad-workflow.md`. Nothing has been measured.

## Do

1. In `docs/probes/ai-cad-workflow.md`, add it to the question, to Alternatives, and as a
   paragraph after Sculta with the same shape ("added 2026-12-22"). Use only these facts, taken
   from the official help page and announcement on 2026-12-22, and link both:
   - Beta on Pro, Max and Ultra; web, desktop, iOS and Android. Uses more of the plan's limits
     than a typical chat.
   - Starts from text, photos, sketches or files: STEP, STL, 3MF, OBJ, DXF, SVG.
   - Exact sizes can be typed per part; there is a Measure tool, hand editing and versions.
   - STEP export has the shapes but no feature history; meshes cannot be exported as STEP.
   - Physics and stress tests are estimates; stress tests take one part at a time.
   - Not stated in those pages: engine, source code or script, clearances, printability checks,
     API or MCP access.
   Links: https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds and
   https://claude.com/changelog/design-3d-parts-in-claude
2. Say what it measures: whether a general product, with no script or repo, reaches the same
   critical measures with fewer iterations and human minutes. Same specification and same
   clearance values as the others. Its STEP is measured with `light_cad/measure.py`; each round in
   which the user asks for a change is one iteration. Note the date and the model shown, because
   a hosted product changes without a version number.
3. Do not change the decision criteria already written, the front matter status, or Results.
4. Add it to the candidates in `docs/roadmap.md` (phase 4) and one row in `docs/references.md`,
   in the table where similar tools are.

## Allowed files

`docs/probes/ai-cad-workflow.md`, `docs/roadmap.md`, `docs/references.md`, this task file. **Do not
touch** anything else; another agent is working on the skills and `README.md` at the same time.

## Acceptance

- `git diff` shows only additions of this candidate; no result or verdict was invented.
- `C:/Users/alvar/Documents/projects_git/light-cad/.venv/Scripts/python.exe -m pytest tests/test_catalog.py -m "not slow"`
  passes, run from this folder (there is no `.venv` in this worktree).

## Result

Done on 2026-12-22.
- Files: `docs/probes/ai-cad-workflow.md` (question, Alternatives, paragraph after Sculta),
  `docs/roadmap.md` (phase 4 candidates), `docs/references.md` (one "Compare LLM-CAD" row) and
  this card.
- Checked: `git diff` adds only this candidate (two edited lines show as -/+ with words added);
  decision criteria, front matter and Results unchanged. `pytest tests/test_catalog.py -m "not slow"`:
  10 passed, 9 deselected.
- Doubtful: the facts and both links come from this card; I did not open the pages. The paragraph
  also says it exports STEP, STL and 3MF, from the card's intro. The front matter `question` is
  generic and was left as it was.
