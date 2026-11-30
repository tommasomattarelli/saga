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

- [Memory & AI] Add gated prompt-cache breakpoints on the stable system prefix for Anthropic and Alibaba models routed through OpenRouter.
- [Memory & AI] Re-send per-step reasoning within a turn for model continuity, with per-step cap and eval capture.
- [Memory & AI] Echo only semantic output on retry, keeping the full raw in provenance (#129).
- [World & DM] Keep the frozen prompt prefix byte-identical until compaction by moving dynamic blocks to the tail.
- [Memory & AI] Send configurable OpenRouter app attribution headers while leaving campaign session affinity intact.

### Internal

- Record owner-authorized clarification of ADR 0021's failed-output contract in a dated note (#129).
- Record owner-authorized placement change for ADR 0022's recalled block in a dated note.
- Align integration fixtures with the dynamic prompt tail; remove a fixture loop that exhausted the generation budget.
