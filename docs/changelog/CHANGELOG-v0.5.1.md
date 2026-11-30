# SAGA v0.5.1 — 2026-11-30

## Highlights

### World & DM

- Keep the frozen prompt prefix byte-identical until compaction by moving dynamic blocks to the tail.

### Memory & AI

- Add gated prompt-cache breakpoints on the stable system prefix for Anthropic and Alibaba models routed through OpenRouter.
- Re-send per-step reasoning within a turn for model continuity, with per-step cap and eval capture.
- Echo only semantic output on retry, keeping the full raw in provenance (#129).
- Send configurable OpenRouter app attribution headers while leaving campaign session affinity intact.


## Internal

- Record owner-authorized clarification of ADR 0021's failed-output contract in a dated note (#129).
- Record owner-authorized placement change for ADR 0022's recalled block in a dated note.
- Align integration fixtures with the dynamic prompt tail; remove a fixture loop that exhausted the generation budget.
