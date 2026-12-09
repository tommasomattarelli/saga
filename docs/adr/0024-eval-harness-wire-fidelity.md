# ADR 0024 — Eval harness wire fidelity

- **Status**: **Accepted** — owner-confirmed closed 2026-12-10; implementation shipped in PR #134 with both stacks green. The 2026-12-08 cache reports remain stale (M).
- **Date**: 2026-12-08
- **Context items / sources**: ADR 0018 (BYOAK per-user configuration), ADR 0019 (no two synchronized copies of a contract), ADR 0021 (no handwritten second schema of truth), ADR 0022/0023 (cache and graph evidence), `backend/eval/README.md`, `saga.config.yaml`, the two read-only code maps produced in this interview, and the 2026-12-08 cache probe evidence under `scratch/cache-diagnostic/`.

Legend: **Decided** = settled by the owner. **Refined** = shape fixed, detail to be hardened during implementation. **TODO** = consciously deferred, with an explicit trigger.

## 1. Context

The eval harnesses that drive DM inference were written at different times and reconstruct the provider request by hand. Production assembles the same request through `dm_node` → `step_system_prompt` → `build_dm_generation_request` → `LocalProvider.send` (`backend/app/core/dm/dm_nodes.py:127-164,275-291`, `dm_generation.py:53-110`, `app/ai/providers/local.py:71-118`). Since `bcccc43` (2026-11-30, `apply_prefix_style`) and `a1bc093` (2026-12-05, static tool set) the two paths no longer agree.

Measured on the 2026-12-08 cache probe payload: the probe system prompt is 14,373 characters and contains a separate `<scene>` block; production would keep only 11,547 characters (`<instructions>/<dm_core>/<engine>/<obligation>`) and move the 2,826-character dynamic tail — character, inventory, `<scene>`, history, recalled memories, dialogue state — into the last user message (54 → 2,880 characters). The probe also uses `get_tool_schemas`/`to_openai_schema` instead of production `generation_tool_declarations`/`to_generation_schema(taxonomy)`, omits the canonical schema appended in `PROMPT_ONLY`, cache markers, `extra_body.provider.require_parameters`, and production response validation.

Consequence: the `identical` and `replay` numbers measured on 2026-12-08 are valid evidence for that wire, not for production. They must not be used to decide `context.cache.enabled` or `context.reasoning.context` until the harness is reattached. This ADR decides how to reattach it once, rather than patching each harness separately.

Scope of this decision: the eval path that creates DM requests. It does not change production behaviour, authorizes no live run, and does not re-run the 2026-12-08 probes.

## 2. Decisions

### A — Perimeter (Decided)

Every eval harness consumes the same production-attached adapter; no harness constructs a DM request by hand. This includes the cache probe, `model_smoke`/shared `live_calls.dm_request`, and `eval/dialogue/trial.py`. Harnesses already on the typed production path — `eval/dialogue/pipeline.py`, `eval/dialogue/conversation.py`, `eval/integrated_memory/`, `eval/attribution/` — keep their implementation but enter the same fidelity gate. Offline-only tools (`eval/recall/`, `eval/scenario_tools/`, `eval/memory_capture.py`) are untouched: they make no LLM request.

### B — Source of truth (Decided)

The canonical wire builder lives in `app`, not in `eval`. `dm_wire_request(...)` in `app/core/dm/dm_generation.py` builds the `GenerationRequest` exactly as `dm_node` does today. The kwargs assembly currently inline in `LocalProvider.send` is extracted into a pure `provider_kwargs(request, provider_kind)` helper in `app/ai/providers/local.py`; both `send` and the eval adapter call that helper. Production gains no new behaviour: this is an extraction, not a redesign.

### C — Fidelity (Decided)

The eval path must be byte-identical to the production body: system prompt with canonical schema in `PROMPT_ONLY`, `apply_prefix_style`, `apply_cache_control`, tool declarations with taxonomy, `tool_choice`, `extra_body`, effective `max_tokens`, attribution headers and `x-session-id`. Equality is proven offline by the golden test in decision L, without contacting a provider.

### D — Grading (Decided, Refined)

Keep the current lexical/deterministic grading (`eval/probes/`, dialogue metrics) for this refactor. Response assembly and grading stay separate: the typed `send` returns a validated response, and any future grader — including an LLM-as-judge — can replace the grading function without touching the wire. No grader abstraction or new judge is built now; a future judge remains an explicit owner decision and would need its own run authorization.

### E — Fixture metadata (Decided)

Requests use production-shaped but declared values for `campaign_id`, `previous_head_turn_id`, `player_action`, `step`, `taxonomy`, `session_affinity` and the destination fingerprint. They are frozen in the manifest with an explicit statement of which values are synthetic. No DB is added to the eval path; no real campaign data is captured for this refactor.

### F — CLI topology (Decided)

Add a single `eval/cli.py` dispatcher with subcommands (`cache`, `smoke`, `dialogue`, `integrated-memory`, `recall`, …) that delegate to the existing modules. Each harness keeps its own manifest, request budget and authorization semantics: the dispatcher is a thin entry point, not a merged pipeline.

### G — `max_tokens` (Decided)

Use the production value (`generation.max_output_tokens` from `saga.config.yaml`, through `OutputLimit`). Cost control stays in the request count, ledger and explicit per-run budget; there is no eval-only output cap in the wire. The cache probe's 1024-character divergence is removed.

### H — Reasoning replay (Decided, TODO boundary)

Eval fixtures stay without `reasoning_details`; do not synthesize reasoning to make a fake pass. ADR/TODO state explicitly that the causal `context.reasoning.context: all_turns` vs `current_turn` comparison remains covered only by an owner-authorized live DM run with `context.cache.wire_dump`. The golden test covers message order and signatures that are actually present in production fixtures.

### I — History window (Decided)

Scenario fixtures pass through production `visible_turn_ids` / `recent_turns` compaction so the history block has the same shape as production. Historical scenario hashes and any scores that depend on them change; they are not silently reused as the new baseline.

### J — Session affinity (Decided)

Use production semantics: header and `GenerationRequest.session_affinity` derive from the same evaluation campaign id, as `integrated_memory` already does. Historical eval session hashes change and must be declared in the manifest, not treated as a regression.

### K — Seam API (Decided)

`dm_wire_request(...)` returns the `GenerationRequest`; `provider_kwargs(...)` returns the pure kwargs dict. The eval adapter calls both. The golden test compares the dict and the headers; `LocalProvider.send` consumes the same helper, so there is no second schema of truth.

### L — Fidelity gate (Decided)

A single offline golden test asserts that, for the same declared inputs, eval-built kwargs equal production-built kwargs — including tool schemas, canonical schema, cache markers, `extra_body` and headers. Any production change that alters the wire turns it red and forces the adapter to be updated. Existing tests that pin legacy bodies are updated to the new source, not supplemented with parallel assertions.

### M — Historical evidence (Decided)

The 2026-12-08 `identical`/`replay` reports stay on disk as evidence of the wire that was actually sent. ADR and TODO mark them **not decision-grade for production**. No rerun is part of this ADR: a new live run needs a new, explicit owner authorization for that exact block.

### N — Documentation (Decided)

This ADR is written at `Proposed` status and the index row is added in the same change. `TODO.md` gets one near-term actionable item pointing at the implementation. A `CHANGELOG.md` `[Unreleased]` internal bullet is added with the implementation commit, not before.

### O — Implementation style (Decided)

Use the `$ponytail full` skill during implementation. Minimum LOC, smallest change that fully solves the task. **No new tests unless genuinely necessary**: the golden kwargs-equality test is the one necessary new test; everything else is an update to an existing test that currently pins the legacy body. Do not add speculative configurability, grader abstractions or helper layers.

### P — Branch and commit granularity (Decided)

Work happens on `refactor/eval-wire-fidelity`, never on `main`, in twelve small logical commits. The first is the docs commit — this ADR, its index row, the `TODO.md` item and the corrected 0023 gate note. The remaining eleven are: (1) extract `provider_kwargs` from `LocalProvider.send`; (2) add `dm_wire_request`; (3) golden kwargs-equality test — the only new test; (4) eval adapter that turns it green; (5) `live_calls.dm_request` + `model_smoke`; (6) cache probe; (7) `dialogue/trial.py`; (8) production history window and affinity in fixtures; (9) `eval/cli.py` dispatcher + README; (10) remaining docs adjustments if needed; (11) `CHANGELOG.md` `[Unreleased]` bullet at completion. The seven-commit cap does not apply: the owner explicitly prefers small, granular commits over one large diff.

## 3. Rejected alternatives

| Decision | Rejected | Why it lost |
|---|---|---|
| A — Perimeter | Only the three legacy builders | Would leave a second class of stale harnesses; "complete" would be false. |
| A — Perimeter | Also rewrite scenario builders and recall benchmark | Much larger blast radius with no wire-fidelity gain: those paths make no LLM request. |
| B — Source of truth | Adapter in `eval/support` | No production change, but it can silently lag behind a production edit until a test notices. |
| B — Source of truth | Recorded production fixtures as golden | Parametrization is impossible; needs a real campaign and DB and cannot drive arbitrary scenarios. |
| C — Fidelity | Prompt assembly only | Cache markers, canonical schema and `extra_body` would still diverge: the cache numbers stay non-transferable. |
| C — Fidelity | Semantic equivalence only | Same blocks, different wire — does not fix the exact defect found. |
| D — Grading | LLM-as-judge now | Cost, non-determinism and a separate authorization; not needed to fix the wire. |
| D — Grading | Grader protocol/abstraction now | Indirection without a second implementation; the owner explicitly chose the smallest change. |
| E — Metadata | Dummy `UUID(int=0)`, no taxonomy | Changes tool descriptions and request identity; cannot be compared with production. |
| E — Metadata | Capture real campaigns | Needs DB and anonymization; out of scope for a harness refactor. |
| F — CLI | Keep separate module entry points | No single discovery point; does not solve the usability complaint. |
| F — CLI | Merge all planners, ledgers and budgets | Cache (fixed 8 requests), dialogue (ledger/budget) and integrated memory (DB) have different authorization models: too risky. |
| G — `max_tokens` | Configurable eval cap | Explicit but makes the body non-identical by construction. |
| G — `max_tokens` | Keep 1024 in the cache probe | Known divergence, declared but still non-transferable. |
| H — Reasoning | Synthetic reasoning in fixtures | Would measure a constructed artefact, not production replay. |
| H — Reasoning | Live run only | Clean, but makes every reasoning question cost quota and owner authorization. |
| I — History | Declare out of scope | Leaves one more block shaped differently from production. |
| I — History | New scenarios only | Two windowing rules to remember; ambiguity returns. |
| J — Affinity | Current uuid5 eval ids | Stable but different from production semantics. |
| J — Affinity | Both header and metadata with different meanings | Flexible on paper, ambiguous in evidence. |
| K — Seam API | Return ready kwargs only | Hides two levels behind one function and risks a second assembly path. |
| K — Seam API | Only `GenerationRequest` plus mock transport | Depends on a mock for body equality; not a pure kwargs function. |
| L — Gate | Manifest snapshots only | Misses headers and `extra_body`; weaker than the defect being fixed. |
| L — Gate | Live probe as the gate | Non-deterministic and cost-bearing; cannot be a CI gate. |
| M — Evidence | Rerun immediately | Requires new authorization and mixes old and new evidence before the gate is green. |
| M — Evidence | Delete old reports | Destroys the trace of what was actually measured. |
| N — Docs | TODO only | Architectural decision would be implicit and lost. |
| N — Docs | ADR only | No actionable backlog item. |
| O — Style | New tests for every migrated harness | Violates the owner's minimum-LOC/no-new-test constraint. |

## 4. Consequences

**Positive**
- One source of truth: production and eval call the same pure builders; a production change is caught by one offline test.
- Cache, reasoning and prompt-quality evidence becomes transferable to the production wire.
- One `eval/cli.py` entry point without merging incompatible budget/authorization models.
- Historical evidence is preserved but honestly labelled.

**Trade-offs / risks**
- Production code changes slightly (extraction from `LocalProvider.send`), so the change must be behaviour-preserving and covered by existing adapter tests.
- Existing eval tests and scenario hashes change; scores based on old fixtures are not comparable after the refactor.
- Byte-identical requests mean the production `max_tokens` and `PROMPT_ONLY` contract are exercised in eval; the response is validated, so lexical grading sees a canonicalized response rather than raw text.
- `apply_cache_control` reads `saga.config.yaml`; eval and production must run with the same config or the golden test will legitimately fail.
- No reasoning replay in fixtures: the causal reasoning question remains live-only and owner-gated.

## 5. Relationship to other ADRs

- **0021** — "derive or otherwise mechanically connect wire contracts to their canonical source; do not create a handwritten second schema of truth": this ADR is the direct application of that rule to eval.
- **0019** — no two synchronized copies of a schema: the hand-built eval DM body was exactly that; it is removed.
- **0018** — per-user providers and credentials: the eval keeps the owner's profile; this ADR changes only how the request is assembled.
- **0017** — NPC dialogue: dialogue trial keeps its beat/marker metrics; only its request assembly changes.
- **0022/0023** — the cache/reasoning watchlist in `TODO.md` is gated on this refactor before any new live comparison.

## 6. Decided vs Open index

| # | Item | Status |
|---|---|---|
| A | Perimeter: all harnesses on the adapter | Decided |
| B | Source of truth in `app`, pure builders | Decided |
| C | Byte-identical wire | Decided |
| D | Legacy grading now; judge future, no abstraction | Decided + Refined |
| E | Production-shaped, declared metadata | Decided |
| F | `eval/cli.py` dispatcher | Decided |
| G | Production `max_tokens`, budget controls cost | Decided |
| H | Reasoning fixture limitation | Decided + TODO trigger |
| I | Production history window | Decided |
| J | Production session affinity | Decided |
| K | `GenerationRequest` + pure kwargs helper | Decided |
| L | Golden kwargs-equality gate | Decided |
| M | 2026-12-08 reports stale, no rerun | Decided |
| N | ADR Proposed + TODO; CHANGELOG at commit | Decided |
| O | `$ponytail full`, no unnecessary new tests, minimal LOC | Decided |
| P | Branch and commit count | Decided — `refactor/eval-wire-fidelity`, 12 granular commits, docs first |

**Sn note (2026-12-10, owner).** This ADR is accepted and closed: PR #134 attached every LLM-driven eval harness to the production wire and added the golden equality test, with backend and frontend checks green. Decision N records the design-time state; decision M still holds — the 2026-12-08 cache reports were not rerun.

## 7. Implementation plan

1. Invoke `$ponytail full`; keep the diff small and the number of touched files minimal.
2. Extract `provider_kwargs` from `LocalProvider.send` and have `send` call it; existing adapter tests must stay green unchanged.
3. Add `dm_wire_request(...)` in `dm_generation.py` using the same helpers as `dm_node`.
4. Add the one necessary golden test: eval adapter kwargs == production kwargs, headers included.
5. Add the eval adapter, then migrate `live_calls.dm_request`, `model_smoke`, the cache probe and `dialogue/trial.py` to it.
6. Add `eval/cli.py` as a thin dispatcher; do not merge manifests, ledgers or budgets.
7. Update scenario fixtures for production `visible_turn_ids` and campaign-derived affinity; update existing tests that pin the old bodies and hashes.
8. Write the `CHANGELOG.md` `[Unreleased]` internal bullet with the implementation commit.
9. Full CI gates for both stacks (`mypy`, `knip`, coverage) before declaring the refactor done. No live provider call is authorized by this ADR.

The twelve-commit breakdown is recorded in decision P, with the docs commit first. No new test is added beyond the golden one; every other test is an update to an assertion that currently pins the legacy body.

**Sn note (2026-12-08, implementation).** `dm_wire_request` is an alias of the existing `build_dm_generation_request`, not a second builder: eval and production call the same function. `provider_kwargs` was extracted from `LocalProvider.send` and `send` now calls it, so the body bytes come from one place. `dm_request` returns a `GenerationRequest` and callers use typed `send`; lexical grading is unchanged. Scenario fixtures have no turn UUIDs, so the history window uses `get_prefix_config().recent_turns` to slice the authored messages instead of calling `visible_turn_ids` directly — same knob, no DB. The cache probe keeps its uuid5 session ids because they are the measured regime variable; its request body is production-identical. All pre-existing tests were updated, with one new golden test. The 2026-12-08 reports were not rerun and remain non-decision-grade.

## 8. Notes / sources

- Code map of the production wire: `app/core/dm/dm_nodes.py`, `app/core/dm/dm_generation.py`, `app/ai/prompts/prefix_style.py`, `app/ai/prompts/prompt_prefix.py`, `app/ai/generation/cache_control.py`, `app/ai/providers/local.py`.
- Code map of the eval divergence: `eval/cache/payloads.py`, `eval/cache/runner.py`, `eval/support/live_calls.py`, `eval/smoke/model_smoke.py`, `eval/dialogue/trial.py`, `eval/dialogue/pipeline.py`, `eval/support/provider_trace.py`.
- Evidence to keep but not use for decisions: `scratch/cache-diagnostic/2026-12-08-deepseek-identical/` and `.../2026-12-08-deepseek-replay/`.
