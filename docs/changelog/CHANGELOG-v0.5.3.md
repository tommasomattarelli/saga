# SAGA v0.5.3 — 2026-12-11

## Highlights

### Gameplay

- DM now names the player canonically in attack tool arguments, avoiding phantom NPC targets (#122).

### World & DM

- Prompt now weaves actor lines into scene prose and forbids re-narrating an attempt or predicting results (#124).

### API

- Interrupted actions no longer consume a turn number (#120).


## Internal

- Patched npm advisories (Dependabot 204–211): cross-spawn, minimatch, react-router, i18next 24→27; added `npm audit` gate to CI.
- Reattached LLM-driven eval harnesses to the production DM wire via pure builders and one golden test; the 2026-12-08 cache reports are marked stale.
