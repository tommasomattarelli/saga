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

- [World & DM] DM prompt now forbids first-person narration and NPC handles that no actor result issued.
- [World & DM] NPC presence, dialogue routing and campaign language verified compliant on the current model suite (#51, #52, #53, #108).
- [World & DM] Actor tool obligations no longer show literal call syntax in the prompt, so calls are not copied into prose (#138).
