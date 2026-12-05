# SAGA v0.5.2 — 2026-12-05

## Highlights

### World & DM

- Keep the DM's tool set and system prompt stable across steps, so reasoning continues through tool results and the closing rule rides in the dynamic tail.
- A closing step whose tool calls are all rejected gets one final LLM pass to narrate the ending from the structured errors.

### Memory & AI

- Replay the provider's full reasoning details across tool steps without truncating them.


## Internal

- Fixed DM wire assembly by merging the dynamic scene block into the player message and refreshing it in place each step, keeping tool results last.
- Added an opt-in wire dump of LLM request kwargs and raw responses to diagnose provider prompt-cache hits.
- Regrouped backend modules by responsibility across `ai`, `memory`, `core` and `services`, mirrored their test layout, and removed the unused engine stub.
