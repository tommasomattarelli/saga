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

- [Gameplay] DM now names the player canonically in attack tool arguments, avoiding phantom NPC targets (#122).
- [World & DM] Prompt now weaves actor lines into scene prose and forbids re-narrating an attempt or predicting results (#124).
- [API] Interrupted actions no longer consume a turn number (#120).

### Internal

- Patched npm advisories (Dependabot 204–211): cross-spawn, minimatch, react-router, i18next 24→27; added `npm audit` gate to CI.
- Reattached LLM-driven eval harnesses to the production DM wire via pure builders and one golden test; the 2026-12-08 cache reports are marked stale.
