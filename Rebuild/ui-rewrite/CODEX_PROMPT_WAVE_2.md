# Codex handoff — UI Rewrite Wave 2

Model: GPT-5.6 Sol
Reasoning: Medium

Repository: `michalnicki/Content-OS`
Base branch: `dev`

Phase 1 (AppShell/foundations) and Phase 2 (Command Center A+D) are already merged.

This Wave intentionally groups three previously separate UI phases into **one Codex session** to conserve weekly usage while preserving frozen scope boundaries.

## Wave 2 screens

Implement in this exact order:

1. Content Run — approved direction B + D
2. Review — approved direction A + B from the first Review board
3. Library — approved direction A + B

Each screen remains a separate implementation checkpoint inside one branch/session.

Do not start Calendar or any later screen in this wave. The goal of this session is to spend the available Codex budget on finishing these three critical screens cleanly rather than broadening scope.

## Read first

Read and obey:

1. `AGENTS.md`
2. `docs/CURRENT_MILESTONE.md`
3. `docs/ui/UI_REWRITE_SPEC_V2.md`
4. `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`
5. `docs/ui/UI_IMPLEMENTATION_PLAN.md`
6. `docs/ui/UI_ACCEPTANCE_CHECKLIST.md`
7. `docs/ui/UI_REFERENCE_MANIFEST.md`
8. `Rebuild/ui-rewrite/CONTENT_RUN_WAVE2_REFERENCE.md`
9. `Rebuild/ui-rewrite/REVIEW_WAVE2_REFERENCE.md`
10. `Rebuild/ui-rewrite/LIBRARY_WAVE2_REFERENCE.md`

Also inspect the canonical backend/product docs for each affected surface before changing UI, especially `docs/CONTENT_RUN_V1.md`, `docs/REVIEW_FEED_SCHEDULING_V1.md` and `docs/VISUAL_INTELLIGENCE_V2.md`.

## Global Wave rules

- One feature branch from current `dev`.
- One screen at a time.
- Commit after each completed screen.
- Run targeted checks after each screen.
- Do **not** stop to ask the user for permission between healthy checkpoints. After a checkpoint passes its targeted validation and is committed, continue directly to the next checkpoint in the same session.
- Stop before the next checkpoint only if the current screen has a real product/correctness blocker, would require violating a product invariant, or cumulative scope has clearly escaped the Wave.
- Do not redesign adjacent modules.
- Do not create parallel state models, engines, or APIs.
- Do not use CI as the debugger.
- Do not reintroduce legacy CSS override layers.
- Prefer retiring screen-specific legacy overrides as each screen gains clear ownership.
- Preserve AppShell and Command Center unless a real compatibility regression is discovered.
- Preserve Human Review, publishing safety, tenancy, provider restrictions and provenance rules.
- Do not escalate model capability unless there is a concrete blocker that Medium cannot resolve.

## CHECKPOINT 1 — Content Run

Approved direction: **B + D**

Purpose:
Content Run is execution/orchestration only.

It is NOT:
- a publishing editor;
- a scheduling screen;
- a final post editor;
- a Review replacement.

Required default hierarchy:
- clear run identity / brief;
- visual pipeline/stage progression;
- current status;
- progress;
- outputs/results/variants;
- failures/gaps/retry-safe state where supported;
- clear handoff toward Review or Production.

Advanced/detail area may include tabs or disclosures for:
- Overview;
- Results;
- Parameters;
- Logs;
- Files.

Normal operator view must not dump raw diagnostics by default.

Strict boundary:

```text
Content Run = execution + outputs + diagnostics
Review      = human content decision
Calendar    = scheduling/planning
Publishing  = downstream external action
```

Do not add:
- caption publishing editor;
- platform selector for publishing;
- schedule controls;
- Publish button.

### Checkpoint 1 validation

Before committing Content Run:
- focused Content Run tests pass;
- browser render verified desktop >=1440;
- browser render verified mobile ~390;
- no horizontal overflow;
- no publish/schedule controls;
- diagnostics secondary;
- no unrelated screen changes.

Commit as a dedicated Content Run checkpoint.

---

## CHECKPOINT 2 — Review

Approved direction: **A + B from the first Review board**

This explicitly supersedes the older Tinder/swipe Review concept.

Purpose:
Deliberate human quality control and approval boundary.

Required hierarchy:
- persistent queue/list of candidates;
- one selected item gets the dominant preview;
- adjacent context/details;
- clear Reject / Request changes / Approve actions;
- immediate navigation to another queued candidate;
- edit as secondary/contextual action.

Do NOT implement:
- swipe gestures as primary flow;
- Tinder-like one-card feed;
- rapid feed approval;
- bulk approval as the primary interaction;
- generation controls inside Review.

Human Review remains the normal approval gate.

Preserve current Review safety, provenance and downstream scheduling boundaries.

### Checkpoint 2 validation

Before committing Review:
- queue remains durable/canonical;
- approve/reject behavior still uses existing backend authority;
- no provider write bypass;
- desktop/mobile browser validation;
- selected candidate preview dominates the workspace;
- queue remains visible/reachable;
- old Tinder-specific UI assumptions/tests are removed only where intentionally superseded;
- do not restore obsolete swipe UI just to satisfy stale tests.

Commit as a dedicated Review checkpoint.

---

## CHECKPOINT 3 — Library

Approved direction: **A + B**

Purpose:
Visual asset browsing first, production-scale density when needed.

Required default:
- visual grid;
- meaningful thumbnails;
- search/filters accessible but secondary to media;
- clear type/state indicators;
- asset detail contextual, not database-table-first.

Dense/production mode:
- smaller thumbnails;
- collections/sources/navigation if useful;
- suitable for high-volume browsing.

The final Library should support both:
- visual browsing;
- denser production browsing.

Do not turn Library into a metadata table.

Preserve:
- current ingest;
- automatic intelligence/indexing state;
- Drive/local/generated source boundaries;
- current analysis/QA contracts;
- current asset detail behavior where still canonical.

### Checkpoint 3 validation

Before committing Library:
- visual grid works;
- dense mode works if implemented/retained;
- asset detail remains functional;
- ingest/source flows remain intact;
- desktop/mobile browser validation;
- large-library UI does not rely on rendering all assets at once;
- no backend indexing regression.

Commit as a dedicated Library checkpoint.

---

## CSS ownership strategy

For each checkpoint:

1. inspect current screen-specific CSS and legacy overrides;
2. identify which rules are still owned by `operator-ui.css`, `product-ui.css`, `styles.css`, or other legacy layers;
3. move presentation ownership into the screen's dedicated stylesheet or clean component layer;
4. remove obsolete screen-specific legacy overrides when the new surface replaces them;
5. do not compensate with new `!important` rules;
6. do not modify AppShell CSS for screen-local layout issues unless truly necessary.

The goal after each checkpoint is not zero legacy CSS globally. The goal is that the migrated screen no longer depends on legacy override precedence for its primary layout.

## Session scope guard

This is one session but still three frozen scopes.

After each checkpoint, report:
- files changed;
- approximate changed lines;
- tests run;
- rendered desktop/mobile result;
- any blocker/follow-up.

Then continue to the next checkpoint automatically if the current one is healthy. Do not wait for a user reply merely because a checkpoint commit was created.

If cumulative implementation starts to sprawl into unrelated systems, stop and keep the remaining screen(s) for the next session.

## Final Wave validation

After all three checkpoints:

1. run all focused tests for Content Run, Review and Library;
2. run `bash scripts/codex_check.sh`;
3. run `bash scripts/codex_preview.sh`;
4. run `python scripts/ui_smoke.py`;
5. run any dedicated Review/Library/Content Run smoke available in repo;
6. inspect actual desktop and mobile rendering for all three screens;
7. inspect browser console;
8. verify Command Center and AppShell did not regress;
9. push branch;
10. use GitHub CI as final validation.

## Final report

Report:
- branch;
- commits, one per checkpoint minimum;
- exact files changed per checkpoint;
- changed-line count per checkpoint;
- legacy CSS retired per screen;
- tests and smoke results;
- desktop/mobile verification;
- CI state;
- unresolved follow-ups.

Do not merge the PR yourself.

Do not start Calendar, Brand, Integrations, Settings or Analytics in this Wave.
