# Probes

Each probe exists because a decision was discussed and settled with numbers instead of an
opinion. Template: [`_template.md`](_template.md).

| Probe | Question | Verdict | Read it when |
| --- | --- | --- | --- |
| [`agent-render`](agent-render.md) | Which render lets Claude see the part well? | ✅ adopt: projected edges + Pillow (15/15 features, 0 new dependencies) | You are going to write or change `scripts/render.py` |
| [`fit-calibration`](fit-calibration.md) | What clearances and hole oversizing does my printer give? | ⏳ open | You are going to touch `light_cad/tolerances.py` or a fit fails |
| [`ai-cad-workflow`](ai-cad-workflow.md) | With which approach does an AI design my parts best, compared with Fusion 360? | ⏳ open | You are going to design a part with AI or change CAD language |
| [`threads-gears-library`](threads-gears-library.md) | Which library draws printable thread and gear pairs next to build123d 0.13? | ✅ adopt: `bd_warehouse` for threads, `py_gearworks` for gears (only one with backlash: 0.200 mm measured) | You are going to add a thread or a gear, or touch the `threads-gears` skill |
| [`threads-gears-coupons`](threads-gears-coupons.md) | What thread clearance and gear backlash does my printer need? | ⏳ open: criterion written 2026-12-17, coupons modelled, not printed | You are going to put a printed thread or gear in a part, or add `THREAD_CLEARANCE` / `GEAR_BACKLASH` to `light_cad/tolerances.py` |

**Verdict**: ✅ adopt · 🟡 conditional · ❌ discard · ⏳ open.

## Rules

- **The decision criterion is written before measuring.** If it is written afterwards, say so.
- **The harness is committed** (`scripts/probes/<slug>.py`) and its docstring links this document.
  The raw output goes to `artifacts/probes/<slug>/` and does not enter git: it is reproduced with
  the seed.
- **A correction does not delete**: a `🛑 CORRECCIÓN (date)` banner is put at the top and the
  good measurement is linked.
- **Hypotheses apart**: what explains a result without having measured it goes in its own
  section, with what would refute it.
- **The front matter rules**: if the verdict changes, it is changed at the top and in this table.
