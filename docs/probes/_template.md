---
# Probe card. /project-audit reads it from shared-standard; keep it in sync with the body.
id: <slug>                      # = file name without .md
title: <Short title>
question: >-
  <The question, in one sentence that can be answered with a number or a yes/no>
status: por-medir               # por-medir | en-curso | medido | descartado
started: YYYY-MM-DD
decided:                        # YYYY-MM-DD when there is a decision
verdict: abierto                # adoptar | condicional | descartar | abierto
evidence:                       # A measured · B observed · C criterion
headline: >-
  <The figure that sums up the result, e.g. "0 vs 15 wrong figures out of 65">
harness: scripts/probes/<slug>.py
run: python scripts/probes/<slug>.py --seed 42
raw: artifacts/probes/<slug>/   # ignored by git
experiments: []                 # IDs from the shared-standard card, e.g. [XX-E03]
---

# <Title>

> <One line: which plan or decision this probe comes from, and what depends on it.>
> Everything here comes from running the harness; nothing comes from a model's card.

<!-- If a later measurement invalidates something, put at the very top:
> 🛑 **CORRECCIÓN (YYYY-MM-DD)**: <what was wrong and where the good figure is>.
-->

## Question

<What you want to know and why it matters now.>

## What the result would decide

<!-- Written BEFORE measuring. If it is filled in afterwards, say so. -->

- If <measurable condition> → <decision>.
- If <another condition> → <another decision>.

## Setup

| | |
| --- | --- |
| **Data** | <sample, size, how it was chosen, what was held out> |
| **Machine** | <CPU/GPU, RAM> |
| **Versions** | <libraries, models, quantisation> |
| **Alternatives** | <what is compared> |

## Metrics

<What is measured and why that metric answers the question.>

## Results

| Alternative | <metric> | <metric> | Cost / time |
| --- | --- | --- | --- |
| | | | |

## What it says

1. <Finding, with its number.>

## Hypotheses

<!-- Explanations, not measurements. Each one with what would refute it. -->

- <Hypothesis>. What would refute it: <measurement>.

## Decision (YYYY-MM-DD)

<What was decided and which alternative was left out.>

**What would reopen it:** <specific condition>.

## How to repeat

```bash
<exact command, with seed>
```

The raw output is left in `artifacts/probes/<slug>/<YYYYMMDD_HHMMSS>/`.

## Limits

- <What this measurement does not answer.>
