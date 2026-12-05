# Changelog

All notable changes to SAGA are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This log is curated by hand — it is not a dump of `git log`. Add entries under
`[Unreleased]` as you work, split into `### Highlights` (user-facing) and
`### Internal`. On release the notes move to
`docs/changelog/CHANGELOG-vX.Y.Z.md` (and the GitHub Release) and
`[Unreleased]` is reset; this root file keeps only `[Unreleased]`.

## [Unreleased]

### Highlights

- [World & DM] Keep the DM's tool set and system prompt stable across steps, so reasoning continues through tool results and the closing rule rides in the dynamic tail.
- [World & DM] A closing step whose tool calls are all rejected gets one final LLM pass to narrate the ending from the structured errors.
- [Memory & AI] Replay the provider's full reasoning details across tool steps without truncating them.

### Internal

- Fixed DM wire assembly by merging the dynamic scene block into the player message and refreshing it in place each step, keeping tool results last.
- Added an opt-in wire dump of LLM request kwargs and raw responses to diagnose provider prompt-cache hits.
- Regrouped backend modules by responsibility across `ai`, `memory`, `core` and `services`, mirrored their test layout, and removed the unused engine stub.
