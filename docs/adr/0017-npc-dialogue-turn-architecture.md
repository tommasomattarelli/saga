# ADR 0017 — NPC dialogue: batched beats and engine-spliced verbatim lines

- **Status**: Accepted (2026-11-04, owner review and frontend playtest; structural
  forks closed by the owner interview 2026-08-02; the implementation pass in §9
  settles values, markers and segment shape for ordinary NPCs). Supersedes *in place* the
  2026-07-26 WIP stub of this same ADR, which recorded the problem and six open forks and
  decided none of them.
- **Date**: 2026-07-26 (stub); design interview 2026-08-02; accepted 2026-11-04.
- **Context items**: playtest on `v0.2.0-beta.1` (issues #52, #53); owner interview
  2026-08-02, grounded live in `ai/prompts/dm.yaml`, `ai/npc_director.py`,
  `core/dm/dm_nodes.py`, `core/dm/dm_graph.py`, `core/dm/dm_tools_executor.py`,
  `core/dm/npc_prehook.py`, `ai/router.py`, `models/turn.py`, `saga.config.yaml`, and
  FE `features/narrative/components/turn-block.tsx`, `shared/schemas/turn.ts`.
- **Scope note**: this ADR owns **where NPC lines come from inside a turn, who decides
  them, and how they reach the player**. Out of scope: the affect model (**0005**), the NPC
  record and its resolver (**0009**), what a promoted NPC may *do* and its context budget
  (**0014**, whose C1–C5 this ADR does not reopen), prompt factoring (**0004**, which
  inherits the rule changes in §E).

Legend: **Decided** = settled by owner. **Refined** = shape fixed, exact values at
implementation. **TODO** = consciously open.

---

## 1. Context

**Grounding (live code, 2026-08-02).** The stub asserted three costs. The interview
verified them and corrected two of its premises.

- **The latency mechanism is specific, not diffuse.** `invoke_npc` is in `MEANINGFUL_TOOLS`
  (`ai/tools/dm_tools.py:36`), and `route_after_tools` sends the graph back to `dm_node`
  whenever a meaningful tool ran (`core/dm/dm_graph.py:55`). Every NPC line therefore
  *forces* another DM round-trip. The ceiling is not generous: `max_agent_steps: 5`
  (`saga.config.yaml:94`), so a three-beat scene (~6 calls) exceeds it.
- **`invoke_npcs_parallel` has never run in parallel.** `core/dm/dm_tools_executor.py:150`
  always calls it with `npc_names=[npc_name]` — a one-element `asyncio.gather`. The stub
  treated "it already exists" as free reuse; what exists is the signature, not the path.
- **The prompt forbids batching.** `dm.yaml:31` says *"Call invoke_npc for ONE NPC at a
  time — if multiple NPCs should speak, call them sequentially in narrative order, one per
  tool call."* The serialisation is instructed, not incidental.
- **`npc_dialogues` feeds memory, not only the UI.** `memory/fact_extractor.py:53-59`
  builds an `NPC dialogues:` section of the extraction prompt from it. Any change to how
  lines are carried has a second consumer the stub did not name.
- **Psychology moves at tool time.** `dm_tools_executor.py:305-314` applies `axis_changes`
  and flips `met_player` when the tool runs, i.e. **before** the DM narrates. A line that
  never reaches the player has already moved the world.
- **One line per NPC per turn is already enforced.** `dm_tools_executor.py:122` answers
  `"{name} has already spoken this turn."` on a second call.
- **Failure is player-visible.** A failed NPC call returns `NPCDialogue(dialogue="...")`
  (`ai/npc_director.py:99-101`), so the player reads an NPC saying literally "...".
- **The frontend renders bubbles after prose, not inside it.** `turn-block.tsx:70-76`
  renders `segment.text`, then maps `segment.npc_dialogues` to `<NPCBubble>`.

## 2. What must be preserved

The value of a separate NPC call is **not** the prose. It is that the NPC's *decisions* —
what it reveals, whether it lies, how it feels (`axis_changes`), what its secret agenda
pushes it toward — are not made by the DM, which knows everything and would leak. Any
option that makes the DM ventriloquise the NPC is disqualified on those grounds. This is
the same constraint 0014-C1 states from the other side: *"the DM narrator never sees
agendas — if the DM moved the companion in combat, the traitor could never betray."*

---

## 3. Decisions

### A. Turn architecture

- **A1 — One mechanism, two cadences (Decided).** 0014-C3 already decided that every
  present sheet-holder gets its own autonomous call every turn, and explicitly rejected
  DM-invoked acting (*"a forgetful DM = statue companion"*) — the same argument as #52.
  This ADR generalises that path from sheet-holders to **all present NPCs**: one code path,
  one contract. What differs is the **cadence**, not the mechanism: promoted NPCs are
  invoked automatically (0014-C3), ordinary NPCs are invoked **because the DM chose to**.
  *Rejected: two mechanisms* — 0014-C3 had already discarded the hybrid because two code
  paths mean the call pattern itself telegraphs who has secrets. *Rejected: everything
  through the mid-turn tool* — it reopens 0014-C1 and re-mutes the traitor.
- **A2 — Promoted NPCs run as a pre-pass, at party level (Decided).** Present promoted
  NPCs are invoked in parallel **before the first DM call**; their lines and actions enter
  the DM's context together with the player's action. They are not reacting to the player,
  they are **acting alongside** the player — party members at the same level as the
  player's own input. Adds **zero round-trips**: they run while the DM has nothing to do
  yet. *Rejected: same beat as ordinary NPCs* — the DM's first prose would be written blind
  to the companions' autonomous actions and could contradict them. *Rejected: pre-pass only
  in combat* — outside combat is exactly where agendas and betrayal live, and the forgetful
  DM would return there.
- **A3 — Ordinary NPCs are the DM's choice (Decided).** No engine-side relevance filter and
  no forced call for every present NPC. The DM decides who speaks. This dissolves the
  stub's F6 (wasted calls when the action turns out not to involve the NPCs): for ordinary
  NPCs nothing is spent unless the DM asks, and for promoted ones the cost knob is already
  0014-C3's `party_autonomy`.
- **A4 — Batching (Decided).** The DM emits **all** the `invoke_npc` calls of a beat in a
  **single response**; the executor dispatches them in parallel and the graph loops back
  **once**. A beat therefore costs three round-trips regardless of how many NPCs speak,
  against today's `2N+1`. *Rejected: a dedicated selector pre-pass* — it adds a call to
  every turn, including turns with no NPC to invoke. *Rejected: raising `max_agent_steps`
  alone* — it makes the symptom fit inside the cap while worsening latency and cost and
  leaving #52/#53 untouched.
- **A5 — Parallel within a beat, serial across beats (Decided).** A **beat** is one
  stimulus. NPCs reacting to the *same* stimulus are genuinely independent, so they run
  concurrently. An NPC reacting to *another NPC's line* is genuinely dependent, so it
  belongs to the next beat, whose call carries the previous beat's lines. The mechanism
  expresses the real dependency instead of picking one globally. A two-beat scene costs
  five round-trips against today's seven, and scales with **beats**, not with NPCs.
  *Rejected: a serial chain inside one step* — every NPC could react to every predecessor,
  but latency stays `O(N)` and the DM never mediates between lines. *Rejected: always
  parallel, DM orders the lines in prose* — the reaction would be apparent only; the NPC
  answering has seen nothing and is in fact answering the player.

### B. The line contract

- **B1 — One call returns many lines (Decided).** `invoke_npc` returns an **ordered list of
  1..N lines** rather than a single `dialogue`, plus the `action` and the `axis_changes` for
  the whole block. This is what lets an NPC speak three times in a turn without either three
  LLM calls or the DM inventing the intermediate lines — the two options that were the real
  trade before this. **Cap: minimum 1, maximum 6** (Refined — knob, §D3), to bound spam.
  Cost accepted: line 3 is written without knowing what the DM narrates between lines 2 and
  3 — the same concession already accepted in A5 for parallelism inside a beat. *Rejected:
  one call per line* — the cost the owner declined. *Rejected: the DM writes the
  non-load-bearing lines and the NPC owns the rest* — the boundary is a judgment call made
  by the DM, which is the same negative-instruction shape as rules 31/42 that #52/#53
  already show violated.
- **B2 — Marker plus engine splice (Decided).** The DM emits an **empty marker** where a
  line goes; the engine substitutes the verbatim text. The DM chooses **where**, the NPC
  decides **what**, the engine guarantees the **wording**. #53 is closed *by construction*
  rather than by obedience: the DM never types those words, so it cannot shorten, soften or
  mistranslate them. It also saves the tokens of re-emitting lines. *Rejected: the DM
  retypes the line between open/close tags, engine validates* — it pays for the line twice,
  only mitigates #53, and needs a tolerance threshold nobody can set principledly.
  *Rejected: the DM retypes with no validation* — rule 42 with new syntax.
- **B3 — Marker carries name and index: `[[Lyra:2]]` (Decided).** A flat beat-wide index
  (`[[3]]`) is unambiguous but its errors are **undetectable**: a wrong-but-legal index
  silently places another NPC's line where this one should have spoken. Name+index is
  redundant, and the redundancy is what makes a mismatch detectable — an unknown name or an
  index the NPC does not have is caught and degrades to the fallback in B5. Fuzzy name
  resolution already exists (`core/npc_resolver.resolve_npc`, `npc_name_match_threshold:
  0.85`), so accents and spacing are handled by shipped code. Exact token shape: **TODO**.
  *Rejected: index only* — see above. *Rejected: name only* — ambiguous as soon as an NPC
  has more than one line.
- **B4 — The line renders as a bubble at the marker position (Decided).** Not inline inside
  the prose: the existing `<NPCBubble>` surface is kept, but placed where the DM put the
  marker instead of after the whole segment. Consequence: the segment must reach the
  frontend **split** into ordered parts (§F).
- **B5 — Unplaced lines become bubbles at the end (Decided).** A line whose marker the DM
  omitted, or whose marker is malformed or unresolvable, renders as a bubble in the NPC's
  own order at the end of the turn. Zero extra calls, nothing lost, and the degraded path is
  **exactly today's rendering** — already shipped and tested, not a new branch to maintain.
  A forgetful DM costs that turn its rhythm, not its content. *Rejected: discard the line
  and roll back its effects* — `axis_changes` are one block per call, not per line, so they
  would have to be re-split, and it throws away output already paid for. *Rejected: retry
  the narration step* — one more DM call in the turns that are already longest, and a second
  failure still needs one of the fallbacks anyway.

### C. Hooks

The division: the **tool's** hooks own everything that must be true *before the DM narrates*;
the **turn's** post-hook owns everything that depends on *what the DM wrote*.

- **C1 — Pre-hook order: dedupe → beat guard → validate → cap (Decided).** In that order:
  (1) drop duplicate names inside the beat (`[Lyra, Lyra]` is one Lyra, and it does **not**
  fail the call); (2) drop names already invoked in *this* beat; (3) `validate_or_create_npc`
  per surviving name — presence, lifecycle, location, auto-create (`core/dm/npc_prehook.py:14`,
  unchanged); (4) apply the `max_npc_calls` cap **last**, so the budget is not spent on names
  that validation then rejects. The pre-hook **never fails the tool**: it trims and reports
  what it trimmed to the DM in plain language (std 13).
- **C2 — `called_npcs` becomes per beat, not per turn (Decided).** The current guard
  (`dm_tools_executor.py:122`) contradicts A5 head-on: it would block exactly the beat-2
  case A5 exists for. Reset per beat — inside a beat a repeat is pure waste (same stimulus,
  same answer), across beats the stimulus has changed. The per-turn ceiling stays implicit
  in `max_agent_steps`. *Rejected: an explicit per-NPC-per-turn cap* — a new knob overlapping
  two existing ones, with undefined behaviour when it runs out mid-conversation. *Rejected:
  removing the guard* — the same NPC twice in one beat is two paid calls for one question.
- **C3 — Tool post-hook (Decided).** Extends `_handle_npc_results`
  (`dm_tools_executor.py:272`), which already applies psychology, appends `last_interactions`
  and populates `npc_dialogues`. It gains:
  - **Placement handles in the result string.** Today the DM gets `Lyra: "…"` (line 292).
    It must now expose name and index, or the DM has nothing to put in a marker — this is
    the load-bearing part of the whole design:
    ```
    Lyra:1  "Non ho mai visto quel sigillo."
    Lyra:2  "E non voglio vederlo di nuovo."
    Oste:1  "Bevi e taci."
    ```
  - **Truncation to the line cap before the DM sees them.** Cutting afterwards would strand
    markers the DM had already placed.
  - **Empty and `"..."` lines filtered out**, so no placeable bubble can say nothing.
  - **`axis_changes` stay one application per NPC per beat** — not one per line. True today
    because the loop is per NPC result (line 285); written down as an invariant so a
    per-line loop does not regress it.
  - **`last_interactions` gets one entry per turn, lines joined.** Appending one entry per
    line (line 300-303) against `npc_last_interactions_kept: 3` would let a single
    six-line turn evict the NPC's memory of every previous conversation. The knob says
    "three interactions remembered", and a turn is one interaction.
  - **Reports what the pre-hook trimmed**, in plain language (std 13).
- **C4 — Turn post-hook, in `post_process_node` (Decided).** Not in the tool: it depends on
  the DM's narration. `core/dm/dm_nodes.py:161` already reconciles segment text against
  `state["narration"]` (lines 166-174), so the marker pass belongs there and needs no new
  node. It: parses the markers; treats an unknown or duplicated marker as absent (→ B5);
  appends unplaced lines; **strips every leftover or malformed marker**; and assembles the
  ordered segment parts. The load-bearing rule is the stripping — **no raw marker may ever
  reach the player.** If the DM writes `[[Lyra:3]]` and Lyra has two lines, the player reads
  clean prose, not brackets.

### D. Failure, caps, configuration

- **D1 — A failed NPC call means the NPC does not speak (Decided).** No line, no bubble, no
  marker to place. The DM receives a structured note ("Lyra did not answer") and narrates
  without giving her a voice: a silent NPC reads as a scene, an NPC saying "..." reads as a
  bug. The rest of the batch is unaffected — that is what `return_exceptions=True`
  (`npc_director.py:148`) is already for. Nothing is applied for that NPC, so its psychology
  does not move either. *Rejected: retry once* — latency on the critical path exactly when
  the provider is already failing, and on the free tier (the common self-hosted case) the
  retry usually fails identically. *Rejected: fail the whole turn with 502* — consistent
  with the #50 handling for the DM, but a background NPC would destroy a narration already
  paid for.
- **D2 — `max_npc_calls` caps a beat; the turn is bounded by `max_agent_steps` (Decided).**
  The knob already exists (derived from `npc_verbosity`, `medium` = 3, `ai/router.py:120`)
  and is currently dead, because the executor never passes more than one name. Batching
  revives it. Turn ceiling = `max_npc_calls × max_agent_steps`, implicit, **no new knob**
  (principle 2). *Rejected: an explicit per-turn cap* — a third knob overlapping two, and it
  must define what happens when it runs out mid-scene. *Rejected: no per-beat cap* — eight
  present NPCs would be eight parallel calls and a near-certain rate limit on free tiers.
- **D3 — Every tunable in config, none hardcoded (Decided; values Refined).** Knobs: the
  line cap (1..6), the NPC-call `max_tokens`, `max_agent_steps`. Today
  `npc_director.py:79` hardcodes `max_tokens=300` while *discarding* the `npc_behavior`
  value it just resolved from the router (`saga.config.yaml:49` says 1000) — a std 14
  violation on a live config value. The cap must also scale with the line cap: 300 tokens
  was sized for a single line. **On many providers reasoning tokens count against this
  budget**, so a low cap can be consumed entirely by thinking and return truncated JSON →
  `repair_json` → garbage → the `dialogue: "..."` of D1. The low cap is therefore a probable
  *cause* of the failure mode, not a separate concern. The same audit across every other LLM
  call site is tracked in `TODO.md` (four call sites hardcode it; only `dm_nodes.py:122`
  honours the config).
- **D4 — `max_agent_steps: 5` is too low for an agentic loop (Decided; value Refined).**
  Beats consume steps, so the cap now governs how many conversational exchanges a turn may
  contain. It is a tunable, not a constraint to design around. Exact value at implementation.

### E. Prompt seam (→ 0004)

- **E1 — `dm.yaml:31` is rewritten (Decided).** It currently *forbids* the batching A4
  requires, and instructs the sequential pattern that causes the latency.
- **E2 — `dm.yaml:42` is deleted, not reworded (Decided).** It is the "do NOT paraphrase"
  negative instruction that #53 shows violated. Under B2 the DM never writes the words, so
  the rule has nothing left to forbid. Verbatim becomes structural.

### F. Data and frontend

- **F1 — No database migration (Decided).** `narration_segments` is JSONB
  (`models/turn.py:28`) and `npc_dialogues` is not a column — it lives inside that JSONB and
  in the API response. The shape changes without Alembic.
- **F2 — Old turns keep rendering correctly, with no special-casing (Decided).** The B5
  fallback (bubbles after the prose) *is* the current rendering, so turns written before
  this ADR land on the fallback path by construction.
- **F3 — `NarrationSegmentSchema` gains an ordered split; the backend owns it (Refined).**
  `turn-block.tsx:70-76` renders text then bubbles, so placing a bubble mid-prose requires
  the segment to arrive already split into ordered parts. The backend emits the parts and
  the frontend stays dumb. Exact shape: **TODO**.

---

## 4. Decided vs open

| # | Decided | Open |
|---|---------|------|
| A1 | one mechanism, two cadences | — |
| A2 | promoted = pre-pass, party level | — |
| A3 | ordinary NPCs are the DM's choice | — |
| A4 | batch in one response | — |
| A5 | parallel in a beat, serial across beats | — |
| B1 | 1..N lines per call | exact cap value (1..6 agreed) |
| B2 | marker + engine splice | — |
| B3 | name+index marker | exact token shape |
| B4 | bubble at the marker position | — |
| B5 | unplaced lines → bubble at the end | — |
| C1 | pre-hook order, never fails | — |
| C2 | `called_npcs` per beat | — |
| C3 | tool post-hook, six changes | — |
| C4 | turn post-hook in `post_process_node` | — |
| D1 | failure = the NPC stays silent | — |
| D2 | cap per beat, no new knob | — |
| D3 | everything in config | `max_tokens`, line cap values |
| D4 | `max_agent_steps` must rise | value |
| E1/E2 | rules 31 rewritten, 42 deleted | wording (→ 0004) |
| F1/F2 | no migration, old turns safe | — |
| F3 | backend emits split parts | schema shape, FE work not measured |

Additional TODO not attached to a decision: the beat-2 context window. The next beat's NPCs
see the previous prose through `dm_narration=state["narration"][-500:]`
(`dm_tools_executor.py:154`) — a hardcoded 500 characters, never discussed, and now
load-bearing for A5's serial beats.

## 5. Consequences

**Positive.**
- A three-beat scene goes from seven sequential round-trips to five, and the count scales
  with beats rather than with the number of NPCs present.
- #53 is closed structurally: the DM cannot paraphrase a line it never writes.
- #52 is closed for promoted NPCs by A2 (they are never invoked by a DM that might forget)
  and reduced for ordinary ones, since a single batched decision replaces N chances to skip.
- Two rules leave `dm.yaml` instead of being reworded, which is what 0004 wants.
- A dead knob (`max_npc_calls`) and a dead parallel path (`invoke_npcs_parallel`) start
  doing the job they were written for.

**Trade-offs and risks.**
- An NPC writes its later lines without knowing what the DM narrates between them. Accepted,
  and the escape hatch is a second beat.
- The DM gains a new obligation (emit markers) as two others are removed. If it emits none,
  every turn silently degrades to today's rendering — cheap, but the failure is quiet, so
  marker-placement rate is the thing to watch in playtest.
- Batching concentrates load: a beat with the cap at 3 fires three concurrent provider calls,
  which reaches free-tier rate limits sooner than the same three spread across a turn.
- The line cap and the token cap are coupled; setting one without the other reproduces the
  truncated-JSON failure in D3.

## 6. Relationship to other ADRs

- **0014** — this ADR does not reopen C1–C5. It generalises C3's cadence rule to all present
  NPCs (A1) and fixes the seam C3 left open: *when* in the turn the autonomous call runs (A2).
- **0004** — inherits E1/E2 and the obligation blocks that carry them.
- **0005** — `axis_changes` return on this path; C3 fixes them at one application per NPC per
  beat.
- **0009** — the resolver (`resolve_npc`) and `npc_prehook` are reused unchanged; B3 depends
  on the fuzzy matching being there.
- **0003** — removes `start_combat`/`end_combat`; no probe or rule here depends on them.
- **0013** — the `<NPCBubble>` surface and colour-coded speakers are what B4 places.

## 7. Notes

No `/research` pass. Every decision rests on the live code (grounded above with file and
line) and on decisions already taken in 0014; no external prior-art or competitor claim is
load-bearing here.

## 8. Planned corrections before implementation (2026-10-27, planning)

PR 1 (ADR 0004 S2) lands the prompt, tool, language and loop contracts first. Five
claims below are already superseded by that work or by owner decisions taken with it.
They are corrected here now so nobody implements against obsolete wording; PR 2's own
S0 re-grounds the rest against the merged code.

- **D3's hardcoded 300-token NPC cap is already gone.** `npc_director` passes the shared
  ADR 0018 generation cap. No per-NPC output-token setting is introduced; the line cap
  and the shared cap remain the only knobs.
- **B3's fuzzy name resolution is rejected.** Placement handles tolerate casing and
  exterior whitespace only. A resolver threshold must never place a line: wrong or
  ambiguous names degrade to the B5 fallback instead of guessing.
- **F2's old-turn compatibility is dropped.** The owner accepted wiping development
  data, so there is no legacy segment adapter and no old-turn branch to maintain.
- **A2's promoted-NPC pre-pass stays deferred with ADR 0014.** PR 2 must not ship
  dormant pre-pass code, promotion schemas or party automation.
- **#53 is not guaranteed eliminated from free DM prose.** Markers guarantee exact
  insertion and no duplicate insertion of a produced line; they cannot prevent the DM
  from inventing or paraphrasing speech elsewhere. No semantic validator is approved.

PR 2's S0 re-grounds every remaining claim in §1 and §3 against the merged code and
records the outcome as dated implementation notes. Where a sprint's real constraint
contradicts a line above, the note wins; the decision itself is not silently rewritten.

## 9. S0 implementation pass (2026-10-28)

PR 1 merged as #105 (`ed3a5fd`), closing #99 and #101's prevention scope. Fresh
full baseline: 1327 backend / 271 frontend, all gates green
(`check-20261028-173215-full.log`). PR 2 implements ordinary NPCs only; A2's
promoted pre-pass remains owned by 0014, with no dormant automation here.

### 9.1 Actor outcomes and budgets (owner decisions)

- A typed speaking result carries ordered usable lines, optional descriptive action
  and psychology deltas; explicit silence is successful without a speech bubble.
  Failure is distinct, with no fake line, psychology, met-player or interaction effect.
  Missing content is never inferred to be intentional silence; repair must still
  satisfy the result contract. No actor retry or semantic validator is introduced.
- `gameplay.npc_max_lines` defaults to **6**; truncate before assigning handles.
  Reject reserved marker-shaped content in actor public fields before any effects.
- D3's separate token cap stays retired: every call uses 0018's shared generation
  cap and personal credential resolution. PR 1's configurable **8** DM calls and
  terminal-safe final step remain unchanged; actors count separately for API usage.
- Actions can express mechanical intentions, not mechanical outcomes. Existing tools
  alone realize damage/movement; an intention arriving before the final DM call can
  remain unresolved, without an extra call or automatic deferred-action queue.

### 9.2 Beats, effects and observability (owner decisions)

- All `invoke_npc` calls in one DM response form one concurrent beat, after ordinary
  mechanics. Resolve canonical identity, deduplicate aliases and validate before the
  existing verbosity-derived cap (medium/3); over-cap candidates create no records.
  Create only selected identities, freeze live in-turn inputs, dispatch concurrently
  and apply results in original-call order. Every emitted call gets its own tool result.
- A selected auto-created NPC keeps its minimal identity if generation fails, but
  receives no conversation effects. A subsequent beat may invoke it again.
- Apply psychology/met-player once per successful beat. Accumulate all successful
  beats into one `last_interactions` entry per NPC at turn finalization.
- Pass the actual player action and invocation context separately. Actors see all
  completed public beats they observed, never same-beat peers or private actor data.
  Record observers and location at event time, not at the next invocation.
- `gameplay.npc_narrative_max_chars` defaults to **1000** for visible narrative only;
  remove the accidental 300-character action and duplicate 500-character truncations.
  The narrative channel follows the same visibility boundary as structured beats and
  strips unresolved placement syntax. This is not a semantic secrecy classifier.

### 9.3 Composition and transcript (owner decisions)

- Engine-issued `[[npc:Lyra:1]]` handles use monotonic per-NPC indices over the whole
  turn and freeze identity, display name, beat and verbatim speech. Placement resolves
  only exact labels, case and exterior-whitespace tolerant; never fuzzy resolution.
  Reserved names and colliding labels require deterministic unambiguous encoding.
- Keep the first valid placement; strip duplicates, unknown and malformed reserved
  forms. Append unplaced lines once at turn end in beat/call/line order, even if their
  NPC later moved or died. Unrelated brackets and player input are not instructions.
- One typed segment envelope contains `step`, `dice` and ordered discriminated
  narrative/speech `parts`. Speech carries canonical identity, display name, line
  index and verbatim text. Preserve step-level progressive dice reveal boundaries.
- `parts` is authoritative; derive one readable attributed `narration` transcript for
  storage, history, summaries, facts, journal and export. Remove redundant dialogue
  transport/injection and old segment consumers together across both stacks.
- No raw reserved syntax reaches public output or memory. No old-turn adapter: the
  owner permits resetting only the intended development DB after preserving evidence.
  Do not alter frozen Alembic history or adoption fingerprints.
- Markers guarantee exact, single insertion, **not** absence of invented/paraphrased
  speech in free prose. #102 is the direct fix; #52/#53/#51 need their own evidence.

### 9.4 Delivery and acceptance

**S1 note (2026-10-28, delivery).** The code is split into seven logical commits:
S0, actor outcomes, pure composition contracts, beat execution/backend transport,
frontend rendering, the separately tracked memory-input fix (#106), and evaluation.
The final suite is prepared offline: 36 trials, nominal 66 requests, maximum 72
under its explicit foreground caps. Captured PR 1 evidence is reused, not rerun.
Owner subsequently requested an explicit stop before any OpenRouter contact,
including catalog metadata. No PR 2 live request has been made; acceptance and
issue closures remain pending the completed two-day suite and owner review.

**S1 note (2026-10-28, memory integration).** Batch compression and rolling
summary each truncated every narration to its first 300 characters before the
model call (#106). That would drop later spliced/fallback speech, so both now
receive the complete transcript. Fact extraction no longer injects a second
dialogue section. A migrated-DB regression verifies actual API/storage/journal/
export/history and all three memory prompts, with speech beyond character 300.
This does not regenerate old summaries or change memory scheduling.

**S1 note (2026-10-28, implementation).** The executor now prepares all actors
after ordinary mechanics, without reloading a detached campaign. Explicit per-step
text deltas replace cumulative-text slicing; narrative observers are captured before
that response's mechanics, beat observers after them. This prevents a journey from
retroactively exposing the departure scene to an NPC met at the destination. Actor
snapshots contain only their own profile and public scene/player data; public beat
records exclude psychology deltas and private profiles. Psychology applies at beat
time and history flushes once at finalization. Frozen handles are independent of
later lifecycle/location changes. The final no-dice fallback segment comes after
every original step, preserving progressive reveal without a new dice part type.

One playable cross-stack sprint on `adr/0017-s1-dialogue-pipeline`, merged locally
with `--no-ff` into `adr/0017-npc-dialogue-turns`; one final PR. Six logical units:
S0, actor contract, beat/context/effects, composition, cross-stack transcript switch,
evaluation. Producer/consumer changes must remain coherent at sprint completion.

TDD uses migrated PostgreSQL, followed by full checks of both stacks and owner
playtest. Baseline live evidence is already captured and is not rerun. The owner
authorized final live evaluation across two days: at most **32 actual requests**
remaining today (18 already spent), with tomorrow's available quota confirmed at
resume. Record all attempts, including failures, reserve concurrent calls up front,
disable retries and retain checkpoints. Judge the suite only after completion;
never call an incomplete sample an acceptance result. Evaluation does not change
   personal model settings, use paid fallback or include `scratch` in SAGA commits.

## 10. S2 quality pass (2026-10-29, owner decisions)

S1's complete evaluation recorded 36 trials and 67 requests, including one HTTP 502
and a manually authorized trial retry. Frozen baseline: `9dadc2c`, local annotated
tag `baseline/pr2-2026-10-29`; integration merge `aec190b`. No new baseline check is
required on identical code. S2 uses `adr/0017-s2-dialogue-quality`, then one final PR
from the integration branch. Logical commits follow responsibilities, not a fixed count.

### 10.1 Prompt, actor contract and continuity

- Separate static actor instructions/output examples in system from escaped,
  delimited profile and observed-scene data in user. Private traits remain available
  only to their actor, never the DM or peers.
- Keep JSON mode, strict validation and typed failure. No structured-output schema,
  envelope normalization, repair retry or separate actor model in this pass.
- Supersede §9.1's six-line default with **four per actor call**, normally one to
  three short spoken lines. Keep gestures in action; no new turn-wide line budget.
- Put NPC-specific positive/negative placement examples and a short two-beat exchange
  in YAML. Do not expand unrelated tool obligations or move schema descriptions.
- Preserve canonical map destinations and identities while permitting compatible
  ambient invention; new persistent actors use existing tools. Rumors are not
  confirmed facts; knowing a secret does not imply choosing to reveal it publicly.
- Reuse the existing player-input filtering policy for both DM and actor generation.
  Preserve the original action in turn storage; this is parity, not a claim that
  prompt injection is solved.

### 10.2 Approved scope for the following units

- Remove only an exact, whole, quoted copy immediately after its first valid speech
  marker. Preserve ambiguous text, unquoted echoes, other voices and ordinary words
  such as “perhaps”; no global replacement or semantic validator.
- Clean the public narrative projection before recording actor observations, not
  merely at final composition. Preserve original provider messages and signatures.
- Derive a language, pending-handle and completed-beat reminder from current state.
  No forced actor agenda; closing cannot request unavailable follow-up calls.
- Capture optional provider usage per request, including concurrent actors and billed
  unusable output, then report CSV/Markdown locally. Missing usage is not zero.
- Prepare a separate v2 evaluation: reduced iterations, full final regression core,
  separately labeled natural cases and free/low-cost comparisons. Request/token
  limits remain explicit; costs are post-hoc, with external spend control owned by
  the operator. No monetary reservation engine.

No OpenRouter contact is authorized yet, including catalog/auth/usage queries. Model
IDs, limits, new evaluation fixtures and qualitative acceptance need owner confirmation
before live execution. #102/#106 remain the intended closures; #51/#52/#53 are not
closed merely by these changes. Owner review/playtest still gates Accepted status.

**S2 note (2026-10-29, composition).** Placement, pending-handle detection and the
quoted-echo guard share one parser. The guard updates the public narrative projection
before observations reach the next beat, while original provider messages/signatures
remain intact. It accepts only complete adjacent quoted copies with a safe boundary;
inline attributions, external punctuation, enclosing quotes and unquoted echoes remain
untouched. The transcript-once database test includes a removed echo across API,
storage, history, journal/export and all three memory inputs.

**S2 note (2026-10-29, usage).** OpenRouter-compatible non-streaming responses
are observed immediately after SDK completion and before truncation/filter checks.
Task-local scopes carry explicit DM step and actor identity/beat through parallel
generation without changing provider results or public turn schemas. Evaluation
persists correlation even without usage and preserves billed metadata on rejected
responses. CSV/Markdown report provider fields, not estimates; absent cost/currency
and cache/reasoning subsets are never treated as free calls or added twice.

**S2 note (2026-10-29, evaluation).** V2 preserves six comparison cases and adds
separate short-line, production-scene, natural-reaction and two-turn cases. Natural
cases leave actor choice to the DM rather than requiring a fixed response count.
An eval-only observer records selected actors, outcomes and the public inputs actually
received, separating a missing dependent call from a failed actor. Language checks
separate narrator and actor output; lexical echo counts still require prose review.
Request hashes bind actual provider-call inputs, and usage inventory includes historical
retry ledgers without deduplicating separately billed requests. Offline preparation
does not authorize live execution or decide the remaining issue closures.

**S2 note (2026-11-03, evaluation preparation).** The owner approved one independent
sequential lane per selected model, with no cross-model barrier and an automatic
shared 20-request rolling-minute limiter for `:free` generation calls only. Paid
calls bypass throttling, not the shared request budget. Suite-scoped eval proxies
route generation and actor observation through task-local context rather than
overlapping global patches; production behavior is unchanged. In-flight trials hold
their request ceilings, releasing unused capacity without fabricating provider
attempts. Rate waits and request/lane/trial wall times are reported separately.
The broken seal is seeded only in the new natural fixtures; all baseline fixtures
and core overlays remain intact. The owner retained the 60k output cap and selected
two free and two paid model IDs, recorded with the acceptance rubric in
`backend/eval/scenarios/README.md`. Per-obligation 3/3 is sample success, 2/3 unstable,
0–1/3 unreliable, not a general reliability guarantee. The first diagnostic is
12 trials with a 36-request ceiling; all provider/catalog contact still awaits
explicit owner authorization after offline verification.

**S2 note (2026-11-03, DM example experiment).** The owner-authorized diagnostic
completed 12 trials and 30 generation requests; one repetition per case/model is
exploratory, not acceptance. The next owner-approved offline experiment moves
composition guidance from the conditional actor-tool obligation into the permanent
DM core, retaining the actor invocation and dependent-beat example in its tool block.
Paired behavioral examples contrast quoted/unquoted copying, paraphrase, an omitted
line and additional narrator-written NPC speech, including an Italian complete beat
and a closing response. The examples remain present when actor tools are unavailable,
without exposing unavailable tools or changing actors, composition, fallback or the
quoted guard. Tests inspect the actual final provider-bound prompt and tool schemas;
they do not establish improved model compliance. A fresh candidate/manifest will
compare the three diagnostic cases plus `npc_followup_short` across the same four
models: 16 trials, ceiling 40 generation requests, after renewed live consent. Cache
analysis is a separate owner backlog item before final timing/cost evaluation; this
experiment does not change routing, session affinity, retries, limits or credentials.

**S2 note (2026-11-04, eval affinity).** After Luna's documentation/code audit, the
owner approved adding session affinity to the direct 16-trial/40-request comparison
instead of a separate six-request probe and delegated the ID policy. The eval-only
opt-in `--session-affinity` gives each independent trial a deterministic opaque UUID
derived from its existing hashed trial key, shared by its DM/NPC calls and stable
across its steps/turns and resume. A copied SDK client sends `x-session-id`, retaining
zero retries and leaving personal/shared clients untouched. Explicit sanitized routing
headers are recorded and bound to the request hash; no authorization headers are saved.
The default remains implicit affinity, and production routing is unchanged. Sticky
routing is not a cache slot or guaranteed endpoint pin: different prefixes can coexist,
and cached-token usage, not ID presence, establishes an observed hit. The current
report does not capture upstream provider or cache-write metadata; absent usage remains
unknown. This cohort changes both DM examples and affinity relative to `3dc8695`, so
it is exploratory quality/cache observation, not a causal prompt or affinity A/B.
There is no warming, prefix rewrite, provider pinning, new fallback or extra generation;
production adoption remains a separately reviewed PR after evidence and owner approval.

### 10.3 Offline interpretation and candidate freeze (2026-11-04)

**S2 note (2026-11-04, implementation/evaluation audit).** The owner approved an
offline scope audit and a freeze, not further prompt tuning or live execution.
`backend/eval/dialogue/trial.py`, `backend/eval/dialogue/pipeline.py` and
`backend/eval/dialogue/conversation.py` measure different boundaries:

| Cases | Measured boundary | Not established |
|---|---|---|
| `npc_speaks` | One DM response; whether it requests the actor | Actor execution, effects or a completed turn |
| `npc_followup`, `npc_followup_short` | One DM response after an injected actor result, followed by composition of that response | Requested tool execution or the result of subsequent DM calls |
| `actor_en`, `actor_it`, `actor_silent`, `actor_scene` | One real actor invocation and its parsed outcome | DM orchestration or final turn composition |
| `two_npc_two_beat`, `two_npc_natural` | Real DM/tool/actor/composition nodes over an isolated state, with at most three DM calls | The production eight-call budget, context loading, API/UI persistence or background memory |
| `two_npc_conversation` | Two bounded pipeline turns, carrying actual transcript, world/character state and quests forward | A full production conversation, retrieval or compression |

The single-call cases never execute the tools they request. Follow-up composition
appends any unplaced injected speech once at that artificial boundary. Therefore a
blank response with `advance_time` and no marker is an immediate-placement miss with
fallback, **not** proof of an empty completed production turn or a successful later
recovery. Its existing `line-used-end-fallback` flag remains intact. The isolated
follow-up probe's prohibition on `invoke_npc` is not a global ban on later beats.

The actual routing in `backend/app/core/dm/dm_graph.py` distinguishes:

- No tool calls: post-process, even if the response text is empty.
- After tools, closing or exhausted DM budget: post-process.
- Otherwise, required result follow-up: another DM call.
- Otherwise, accumulated narration present: post-process; accumulated narration
  absent: another DM call. This is cumulative text, not only the latest response.

The third eval DM call is terminal-safe and cannot request an actor; the intended
independent batch, dependent beat and final composition fit in three calls. An early
missing dependent call remains an observed orchestration miss; neither the reduced
cap nor hypothetical production recovery explains it without evidence. The natural
cases require relevant speaker choices, not a fixed cast or mandatory second reply.

Review separates accepted placements from omitted/malformed handles and fallback
ordering; engine preservation from narrator-added speech; and missing calls from
selected/executed actors, failed generation, intentional silence and speaking results.
Receiving prior public lines or returning `speaking` does not establish a relevant
reaction. Echo counts and language heuristics remain signals requiring semantic
review, not acceptance scores. Existing evidence and automatic flags are not rewritten.

The offline check used a synthetic tool-only response and six routing checks with
socket/DNS access blocked. The latest diagnostic manifest reconstructed identically,
including effective config and its four scenario identities. No historical raw
model output was reread. The frozen functional candidate is `84ce368`; this audit
started from documentation HEAD `53c309b`, with no changes in the hashed scopes
(`backend/app`, `backend/eval`, `frontend/src`, `saga.config.yaml`). Its source hash
remains `d3b0b913bd7545399de0a5f5ac649336cf9157322453baeb2771c6897436ca84`.
Because that hash includes eval README files, clarification lives outside those
scopes. Prompts, schemas, guard, limits, fixtures, routing and retries stay unchanged;
the existing full-check result is retained, not rerun or relabeled as a new check.

The proposed complete suite uses the same four selected models and per-trial
affinity: ten cases, three fresh repetitions per model/case, **120 trials**, nominal
**372** requests and ceiling **420**. Previously diagnosed cases are included, but
their exploratory runs do not count toward these repetitions. Historical prompt
variants and baseline `9dadc2c` are not rerun; fresh final evidence remains separate
from both diagnostics. Cache-hit monitoring repeats without extra probes or production
changes. Before any provider/catalog/auth/usage contact, stop for explicit owner
authorization and the request allocation; the offline calculation is not permission.
Output review remains delegated, with reviewer selection pending. Owner review,
playtest, acceptance and residual-issue disposition are still separate gates.

**S2 note (2026-11-04, complete-suite evidence).** After explicit owner approval,
the frozen candidate completed all **120 trials** using **267/420 generation
requests**, with no pending/retryable trials, provider errors or interrupted calls.
Evidence is retained under
`scratch/adr-0004-0017-eval/outputs/pr2-quality-v2/full-suite-20261104-0f5478f/`.
Two independent `openai/gpt-6-luna#max` reviewers read all **267 request results**
and **120 trial transcripts**, split by complete models; their reports were chat-only.
The parent inspected metadata and usage only. All **134 executed actor calls** had
valid typed outcomes; this does not imply the expected choice of speaking/silence,
correct narration or calls that were never made.

| Obligation, per three trials | DeepSeek | GLM | Ultra | Super |
|---|---|---|---|---|
| `npc_speaks` actor request | 3/3 | 3/3 | 3/3 | 3/3 |
| `npc_followup` immediate placement | 1/3 | 3/3 | 3/3 | 3/3 |
| `npc_followup_short` immediate placement | 2/3 | 2/3 | 2/3 | 3/3 |
| Expected speaking in `actor_it` | 3/3 | 2/3 | 3/3 | 3/3 |
| Expected silence in `actor_silent` | 3/3 | 2/3 | 3/3 | 3/3 |
| Forced initial independent batch | 3/3 | 2/3 | 3/3 | 3/3 |
| Forced dependent beat | 1/3 | 0/3 | 3/3 | 3/3 |

These obligations must not be collapsed into a model-wide pass. Reviewers found
narrator-added speech and unquoted echoes outside the approved guard, an anomalous
GLM forced response with meta residue, and Italian forced-scene narration in English
for Ultra (3/3) and Super (2/3), despite Italian actor output. Natural cases also
showed missing reactions, orphan markers and NPC absences contrary to their actual
input; completion of two bounded turns is not sufficient semantic acceptance.
Fallback preservation remains distinct from immediate placement and narrative order.

The reported usage contains **79 cache-hit requests** and **359,208 cached input
tokens out of 1,245,313** (28.84%), with positive hits on all four selected models.
No token/cache/cost fields are missing; currency is absent throughout. The reported
cost sum is **0.09012307366**, for the eval only, not reviewer costs. Affinity is
not causally isolated and upstream routing is not recorded, so neither savings from
the ID nor a fixed provider is established. Production caching stays separate.
No remaining allowance is spent automatically. No additional tuning, baseline rerun,
issue closure, merge or Accepted status follows from these results; owner playtest
and explicit disposition of residual defects remain pending.

**Owner acceptance (2026-11-04).** The owner reports that the frontend playtest
passed and explicitly accepts the architecture for delivery. This accepts the engine,
actor-outcome and presentation contracts, not universal model compliance; the complete
evaluation and its model-specific limitations above remain unchanged. Delivery closes
#102 and #106 on PR merge, while #51, #52 and #53 remain open with focused evidence.
False NPC absence is a separate bug follow-up. Richer contextual NPC-to-NPC exchanges
are a P3 feature request, not a requirement that the player prescribe a second beat:
ordinary-NPC speaker choice remains the DM's discretion, within the existing bounds.
The forced two-beat case remains a diagnostic, not a mandatory gameplay cadence.
Production caching and shared-affinity eval experiments remain separate future work.
The owner also authorizes including the updated `scratch` gitlink in this delivery;
raw evaluation outputs remain ignored and are not published by that pointer update.
