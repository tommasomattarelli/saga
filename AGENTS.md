# SAGA — Project Guide

## Overview
SAGA is an AI-driven tabletop RPG engine designed to replicate the infinite possibilities of D&D. An expert AI Dungeon Master (DM) maintains authority over the world, adjudicating player actions through complex narrative logic and dice-based mechanics.

### Core Pillars
- **Intelligent AI Routing**: Dynamically selects models (custom `ai/router.py`) based on importance (GPT-5/Opus for narrative peaks, Gemini Flash for background world-sim).
- **Semantic Memory**: Uses `pgvector` for "long-term storytelling recall" — the DM remembers thematically relevant past events.
- **Living World**: Full state persistence (JSONB) of world state, factions, and NPC psychology that moves forward independently.
- **Data Sovereignty**: Open-source, self-hostable, with full campaign export/import (JSON).

## Essential Commands
Runtime pins live in `backend/.python-version` and `frontend/.node-version`.
Frontend Make targets and Git hooks select pinned Node automatically without
changing global runtimes; direct commands use the launcher below. `uv` provisions
the pinned Python.

### Backend (uv based)
- **Install**: `cd backend && uv sync --locked`
- **Run**: `cd backend && uv run uvicorn app.main:app --reload`
- **Test (unit, no infra)**: `cd backend && uv run python -m pytest tests/unit --noconftest -q`
- **Test (all)**: `cd backend && uv run python -m pytest tests/unit tests/integration tests/playtest`
- **Lint/Format**: `cd backend && uv run ruff check . && uv run ruff format .`
- **Full check (what CI runs)**: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run python -m pytest tests/unit` — **`mypy` is a CI gate**: ruff alone passing is not "green".
- **Migrations**: `cd backend && alembic upgrade head`

### Frontend (npm based)
- **Install**: `cd frontend && bash ../scripts/with_node.sh npm ci`
- **Run**: `cd frontend && bash ../scripts/with_node.sh npm run dev`
- **Test**: `make test-frontend`
- **Lint/Format**: `make lint-frontend && make format-frontend`
- **Full check (what CI runs)**: `cd frontend && bash ../scripts/with_node.sh npm run lint && bash ../scripts/with_node.sh npx tsc --noEmit && bash ../scripts/with_node.sh npm run knip && bash ../scripts/with_node.sh npm run test:coverage -- --run` — **`knip` and coverage thresholds are CI gates**: passing tests alone does not make the stack green.

- **Status/checks (OpenCode)**: prefer `saga_status` and `saga_check` over ad-hoc `curl`/`git`/`pytest`; results are cached and single-flight.

For direct commands in Windows PowerShell, use
`powershell -NoProfile -ExecutionPolicy Bypass -File ..\scripts\with_node.ps1`
instead of `bash ../scripts/with_node.sh`. Launchers reuse the native installer cache
(`~/.local/share/saga` or `%LOCALAPPDATA%\SAGA`); `SAGA_INSTALL_ROOT` overrides it.

### Infrastructure (Docker)
- **Up**: `make test-infra-up` (Test DB) | `docker-compose up -d` (Prod-like)
- **Down**: `make test-infra-down` | `docker-compose down`
- **Full tests**: `make test-all` starts the test DB, runs backend and frontend tests, and tears the DB down even after failures.

### Release (maintainer)
- **Preview**: `bash scripts/release.sh <version> --dry-run` (renders the changelog + diff + the exact git/gh commands, then reverts — no changes kept)
- **Cut it**: `bash scripts/release.sh <version>` (from a clean `main`; e.g. `0.2.0` or `0.1.0-beta.2`)

## How We Work

Four principles that bias toward caution over speed. For trivial tasks, use judgment.

1. **Think before coding.** State assumptions explicitly. If multiple interpretations exist, surface them — don't pick silently. If a simpler approach exists, say so and push back when warranted. When something is genuinely unclear, stop and ask (use the question tool) *before* writing, not after the mistake.
2. **Simplicity first.** The minimum code that solves the problem, nothing speculative. No features beyond what was asked, no abstractions for single-use code, no unrequested configurability, no error handling for impossible scenarios. If 200 lines could be 50, rewrite. Test: "would a senior engineer call this overcomplicated?"
3. **Surgical changes.** Every changed line must trace to the request. Don't "improve" adjacent code, comments, or formatting; match existing style even if you'd do it differently. Remove only the orphans *your* change created. If you spot pre-existing dead code, mention it — don't delete it unasked.
4. **Verify before "done".** Turn the task into a checkable goal (a failing test made green, a passing suite) and loop until verified. Never claim done without running the check. Consult a second reviewer through the active harness, when available, before substantial or architectural work and at checkpoints — but only when another opinion could materially change the outcome, not as a reflex on trivial tasks.

## Engineering Standards

Non-negotiable technical constraints. Referenced elsewhere by number — keep the numbering stable.

1. **TDD First**: Write failing integration/unit tests before implementation. Use 100% real DB for core flows.
2. **No Verbose Comments**: Code must be self-documenting. Comment ONLY "Why", never "What". No docstrings for internal logic.
3. **Type Safety**: Mandatory Python type hints and TypeScript interfaces. Zero `any` tolerance.
4. **Async Everything**: Non-blocking I/O for DB, AI, and WebSockets.
5. **Database First**: Use real PostgreSQL 16 features (pgvector, JSONB) over mock-heavy unit tests.
6. **Error Handling**: Fail fast, use specific HTTP exceptions, and return structured error JSON.
7. **Clean Architecture**: Services handle logic, Models handle schema, API handlers are thin wrappers.
8. **AI Engine**: All calls must go through `ai/router.py` for cost/importance scoring.
9. **Naming**: snake_case for Python (all files/vars/funcs), camelCase for TS (vars/funcs) and PascalCase for Components/Types.
10. **Commits**: Conventional Commits only (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`). One logical change per commit.
11. **Workflow**: Always `test-infra-up` -> Write failing Integration Test -> Implementation -> Refactor.
12. **No god classes**: No files mixing multiple responsibilities, and no files over ~300 lines.
13. **LLM-readable errors**: Tool error messages must never expose Python stack traces, exception types, or internal paths. Sanitize to a short human-readable sentence before feeding back to the LLM (see `execute_tool` in `dm_tools.py`).
14. **Config-first for new behavior**: Any new gameplay parameter, feature toggle, or AI cost knob goes in `saga.config.yaml` with a sensible default. Never hardcode tunable values in Python.
15. **DB sessions must not span LLM calls**: Open session → read data → close → call LLM → open session → write result. Never hold a DB session open across an LLM invocation.
16. **Validate credentials at startup**: `jwt_secret` and any security credential MUST be validated at startup — a `"change-me"` default is not acceptable in production. Use a Pydantic validator or fail-fast check in `config.py`.
17. **JWT not in query parameters**: JWT tokens must never be passed as query parameters (exposed in logs and browser history). Use `Authorization: Bearer` header or an initial WS handshake.
18. **Auth tokens not in localStorage**: Frontend auth tokens (access + refresh) must not be stored in localStorage (XSS vulnerable). Use httpOnly cookies or a memory-only store.
19. **Hard cap on agent loops**: Every LangGraph coordinator loop MUST have a `max_iterations` hard cap. No open-ended loops.

## Session Protocol

Every working session follows the same ritual so state is never lost between them.

Repository skills live in `.agents/skills/`. Invoke them through the active harness's skill mechanism; skill names and workflows are harness-independent.

- **Start** (`catchup` skill): reconstruct state — skim `CHANGELOG.md` `[Unreleased]` and the `## NOW` items in `TODO.md`. Load the latest ADRs or `docs/AGENTIC_ARCHITECTURE.md` when a deeper pass is needed. Confirm the tree is green before changing anything.
- **During**: work on a **feature branch, never commit directly to `main`** — use the catchup skill to surface the current branch at Start; if it's `main`, branch before changing anything. Land work via PR, as the git history does. Then: one commit per logical change (standard 10); add a `CHANGELOG.md` `[Unreleased]` entry in the same commit; any architectural decision → a new ADR in `docs/adr/` in that same commit (docs-as-code).
- **Implementing an ADR** (`adr-implement` skill): follow normal project branch and commit defaults unless an approved implementation plan or explicit owner instruction specifies otherwise; approved exceptions may set the base, topology, commit heuristic, or check cadence. Consult the skill for bounded delegation, per-block targeted checks, and correctness/slop review before each commit; it is authoritative for the ADR workflow.
- **Parallel implementation**: create isolated worktrees and private workflow controllers automatically when implementation agents need independent indexes or hook barriers; do not request repeated setup approval, and integrate reviewed commits through verified local cherry-picks without inferring push, merge, rebase, or live-run authorization. Every worktree records its own checks and requires a fresh, independent correctness-and-slop reviewer; an implementer never reviews or approves its own changes.
- **Evaluation runs**: follow [`backend/eval/README.md`](backend/eval/README.md) for scenario preparation, offline checks and live-run safeguards. Before running any evaluation that can contact an external provider or incur charges/use quota, obtain explicit owner authorization for that run; do not infer approval from a previous run. Use the guide to distinguish offline dry-runs from live invocations.
- **End** (`wrap-up` skill): ensure `[Unreleased]` reflects actual shipped work and **delete only completed** `TODO.md` items. Outside an active ADR implementation workflow, preserve the default wrap-up behavior: run the full check of both stacks (Essential Commands) before declaring the session done. An active ADR workflow may pause with a persistent machine checkpoint recording known red or unverified work; do not force a WIP commit or full rerun merely to pause. Full checks for both stacks, including `mypy`, `knip`, and coverage, remain mandatory before ADR branch completion or delivery. Focused checks never establish full-green status.
- **Repository layout**: the project lives in `~/Desktop/saga` as a normal checkout of `main` — never leave it bare; agent worktrees are additional checkouts beside it, and `~/Desktop/saga` stays the one VS Code opens.

## Commit Convention

[Conventional Commits](https://www.conventionalcommits.org/) with a **mandatory scope**. Keep messages short.

- **Format**: `type(scope): subject (BACKLOG-ID)` — e.g. `refactor(api): split DB session lifecycle (A-3)`.
- **Type**: one of `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `build`, `ci`.
- **Scope**: always present — the area touched (`api`, `core`, `dm`, `combat`, `memory`, `ai`, `auth`, `config`, `frontend`, `docs`, …).
- **Subject**: imperative mood, lowercase, no trailing period, ~50 chars.
- **Backlog ID**: when a commit closes an `AUDIT` item, suffix it in parens — `(A-3)`, `(B-M11)`, `(F-L10)`.
- **Body**: only when the *why* isn't obvious from the subject — 1–3 short lines. Substantial rationale goes in an ADR, not the commit body.
- **Never** add co-author trailers (`Co-Authored-By`, tool attribution, etc.). Plain messages only.
- One logical change per commit (standard 10).
- **Granularity**: a commit is one *logical* unit — a module with its tests, a coherent fix, a docs unit — not one *small* unit and not a sprint-wide mega-commit. Prefer several small, reviewable commits over a single +1000/−300 diff: a large commit hides review. A branch should stay reviewable; if it grows past ~10 commits, check that you are not mixing unrelated work or committing intermediate test-first steps — group same-logic commits with an interactive rebase before review instead of splitting one decision into many tiny commits.
- **Amend, don't stack**: a fix to work already committed on the branch — a forgotten file, a typo, a lint fix — is an `--amend` to the commit that owns it, not a new one. Follow-up commits are for genuinely new logical units. (Amending is safe here: branches are pushed by one person and reviewed as a whole.)

## Issue Convention

Issues carry the **same title grammar as commits**, so issue → branch → commit → PR reads as one line. That grammar is a **triage output, not a reporter input**: the forms ask for plain prose, and the title is rewritten on triage.

- **When something earns an issue**: a defect someone can hit, or a user-visible ask. Not every thought. Design directions, refactors and "we should look at this someday" stay in `TODO.md` — an issue you would open and close yourself in the same session was never an issue.
- **Title**: `type(scope): subject` — e.g. `fix(dm): npc resolver loops on a near-miss name`. Same types and scopes as commits. **Rewrite it at triage** — asking a player to know Conventional Commits costs them minutes and saves you seconds.
- **Type — native GitHub issue type**, one value: `Bug` · `Feature` · `Task`. The issue forms set it at creation.
- **Fields — set at triage**, never by the reporter (GitHub fields cannot be pre-filled by issue forms):
  - `Priority` — `Urgent` (blocks play, corrupts data, leaks secrets) · `High` (major feature broken, no workaround) · `Medium` (wrong but has a workaround) · `Low` (cosmetic/polish).
  - `Area` — mirrors the commit scopes (`dm`, `ai`, `world`, `combat`, `memory`, `frontend`, `api`, `auth`, `config`, `installer`, `infra`); more than one is fine.
  - Status labels are additive: `needs-repro`, `blocked`, `good first issue`, `help wanted`.
- **Title, `Priority` and `Area` are set at triage, never by the reporter** — the forms deliberately don't ask for any of them.
- **Setting `Priority`/`Area` from the CLI**: `gh issue edit` has no flags for custom fields; use `gh api graphql`. IDs are repo-specific — discover them once with `query { repository(owner:"OWNER",name:"REPO"){ issueFields(first:50){ nodes{ ... on IssueFieldSingleSelect{id name options{id name}} ... on IssueFieldMultiSelect{id name options{id name}} } } } }`, then set them with `mutation { setIssueFieldValue(input:{issueId:"I_…",issueFields:[{fieldId:"IFSS_…",singleSelectOptionId:"IFSSO_…"},{fieldId:"IFMS_…",multiSelectOptionIds:["IFSSO_…"]}]}){__typename} }`. `Priority` is single-select, `Area` multi-select; never hardcode the IDs.
- **Templates**: YAML forms in `.github/ISSUE_TEMPLATE/` (blank issues disabled). Kept deliberately loose — free prose, only the fields that decide whether a report is actionable at all are required (version, install + provider, what happened, repro). Every added required field is a report that doesn't get filed; don't grow them back.
- **Branches are not per-issue**: a branch is one *reviewable unit of work*. Several issues that are logically the same change (same module, same fix) belong on one branch and close together — the PR body carries a `Closes #NN` per issue. Splitting related work to keep a 1:1 issue↔branch map buys nothing and costs a review round each.
- **Closing the loop**: the fix commit names the issue — `fix(dm): … (#NN)` — and the PR body says `Closes #NN`. `release.sh` then tags the release note `(#NN)`.
- **Issue vs `TODO.md`**: a defect or a user-visible ask → issue. Forward design work, refactors, and directions stay in `TODO.md` (see Documentation).

## Versioning & Releases

[SemVer](https://semver.org), still pre-1.0 (schema/API churns freely until `1.0.0`).

- **Tags**: `v`-prefixed, on `main` only — `v0.2.5`, pre-releases `v0.2.5-beta.1` / `-rc.1` (mark them "pre-release" on GitHub).
- **0.x bumps**: features *and* breaking changes → **minor** (`0.2`→`0.3`); bug fixes → **patch** (`0.2.5`→`0.2.6`).
- **Branching**: GitHub Flow — short-lived `feat/*`/`fix/*` off `main`, **merge commit** via PR (never squash: the commit series is the point — see Commit Convention "Granularity" — and squashing collapses it). No long-lived `develop`/release branches; a release is a **tag on `main` after merge**, not a branch. A `release/0.x` branch is created on demand only to patch an already-tagged release.
- **Release notes**: `release.sh` regroups `[Unreleased]`'s `### Highlights` **by area** — each bullet's `[Area]` tag becomes its `### <Area>` header (areas: Gameplay · World & DM · UI · Installer · Memory & AI · Infra · Docs). Append `(@handle)` for outside contributors and `(#NN)` when the release closes an issue; `### Internal` is not published.
- **Release flow**: `scripts/release.sh <version> [--dry-run]` does it end-to-end — writes the grouped notes to `docs/changelog/CHANGELOG-vX.Y.Z.md`, resets root `[Unreleased]`, bumps the installer `REF`, then commits, tags `main`, and publishes the GitHub Release (pre-release for beta/rc). Run `--dry-run` first; manifest versions are deliberately not bumped (pre-release PEP440/npm divergence).

## Documentation

- **Where things go**: see [`docs/README.md`](docs/README.md) for the full map. Active docs use `UPPER_SNAKE_CASE.md`; ADRs use `NNNN-kebab-title.md`.
- **Issues vs `TODO.md`**: bugs and user reports → GitHub issues (a closing release tags them `(#NN)` in the notes); `TODO.md` stays the curated forward backlog — features, refactors, design directions. **It is pruned, never ticked**: a finished item is *deleted*, not marked `[x]`, because the CHANGELOG, the ADRs, the git log and the issues already hold it. Only what would otherwise be lost stays.
- **CHANGELOG.md**: hand-curated ([Keep a Changelog](https://keepachangelog.com/) + SemVer), not a `git log` dump. Entries accrue under `[Unreleased]`, split into **`### Highlights`** (user-facing: UI/UX, gameplay, fixes — regrouped into the release notes at release, see Versioning & Releases) and **`### Internal`** (ADRs, CI, refactors). Highlights bullets are written `- [Area] text` (areas above) so `release.sh` can group them; `### Internal` takes free-form bullets (optionally `#### Added`/`Removed`/… subsections). The root file keeps only `[Unreleased]`; each released version moves to `docs/changelog/CHANGELOG-vX.Y.Z.md`.
  - **Length — one sentence, ~30 words, hard cap.** A bullet says *what changed* and stops. **No sub-bullets, no code blocks, no quoted model output, no second sentence.** The reproduction, the rationale, the alternatives and the evidence belong to the issue or the ADR the bullet points at — that is what `(#NN)` is for, and since the tracker is public the reader can follow it. If one sentence can't carry the change, it needs an issue or an ADR, not a longer bullet.
  - **Internal bullets**: same cap, usually shorter.
  - The cap is tightest in `[Unreleased]`, where entries accrue fastest and get re-read every session. A bullet that has grown past one line is a bullet nobody reads.
- **ADRs are append-only**: never edit an accepted decision — write a new one that supersedes it.
- **An ADR's claims about existing code are predictions until implemented.** It is written before the code exists, so "the engine already does X" is a guess that only the sprint can test. When implementation contradicts a `Proposed` ADR, it takes a **dated implementation note** next to the decision it corrects (`**Sn note (YYYY-MM-DD, implementation).** …`) saying what the code forced and why — never a silent edit, and never a new decision (that is an `adr` skill question). ADRs that gate others are the ones that matter here: their contracts get read as fact.
- **ADR index**: [`docs/adr/README.md`](docs/adr/README.md) tabulates every ADR (status, last movement, one-line direction) — read it before opening an ADR or writing a new one. Hand-maintained: writing or evolving an ADR updates its row in the same commit.
- **Archive, don't delete**: superseded docs move to `docs/archive/`, keeping naming and history.
- Folder **scratch/** is for file that do not have to be committed, it is a standalone repo-submodule.

## File Locations
- **Game Engine**: `backend/app/core/`
- **AI Logic**: `backend/app/ai/`
- **Models**: `backend/app/models/`
- **REST API**: `backend/app/api/`
- **Templates**: `templates/` (YAML)
- **Evaluation tools and scenarios**: `backend/eval/` — workflows and safeguards are in [`backend/eval/README.md`](backend/eval/README.md).
