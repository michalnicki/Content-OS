# Content Run — approved B + D implementation reference

Status: APPROVED / binding for UI Rewrite Wave 2
Updated: 2026-11-11

This document translates the approved **Content Run B + D** direction into an implementation-grade contract.

It supplements:
- `docs/CONTENT_RUN_V1.md`
- `docs/ui/UI_REWRITE_SPEC_V2.md`
- `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`

## Product role

Content Run is the detailed execution view for one persisted Content Run / ContentSession.

It answers:
- What did the operator ask for?
- What stage is the run in?
- What has completed?
- What outputs/results exist?
- What is blocked or missing?
- What exact persisted parameters/provenance belong to this run?

It is NOT:
- a post editor;
- a publishing screen;
- a scheduling screen;
- a Review replacement;
- a second orchestration engine.

## Approved composition

### B contribution: pipeline-first execution view

The default surface should visually prioritize:
1. run identity / brief;
2. current status and stage;
3. pipeline progression;
4. overall output progress;
5. outputs/results;
6. blockers/gaps;
7. valid run controls.

Pipeline stages should be readable as a progression, not as raw job rows.

Do not fabricate stages. Use canonical persisted pipeline/job state.

### D contribution: structured advanced detail

Advanced information belongs in a secondary tab/disclosure system such as:

- Overview
- Results
- Parameters
- Logs
- Files

Only expose tabs when the underlying data is real and useful.

Do not invent empty technical tabs purely to match a visual concept.

Default operator view should remain readable even when diagnostics are extensive.

## Default Overview

The Overview should include:
- brief / goal;
- target profiles;
- output type;
- requested total;
- status;
- current stage;
- progress;
- Review-ready count;
- produced count;
- gap count;
- timestamps where useful;
- safe pause/resume/cancel controls only if canonical backend permits them;
- warnings/blockers;
- clear next-step/handoff state.

## Results

Results should represent persisted run outputs and references already available through the current model/API.

May include:
- Review candidate references;
- produced assets/artifacts;
- scripts/briefs/storyboards/other Production artifacts;
- gaps or missing outputs.

Do not materialize new Posts or provider objects in the UI.

## Parameters

Parameters should show frozen request/configuration data already persisted for this run.

Examples:
- brief;
- target profiles;
- target count;
- output type;
- horizon;
- start date;
- request identity;
- relevant frozen allocation/planning values.

Raw internals that are only useful for debugging belong in Developer/Advanced detail.

## Logs / diagnostics

Logs are secondary.

Allowed:
- persisted job state;
- errors;
- retries;
- reconciliation blockers;
- diagnostic metadata already exposed by canonical APIs.

Do not dump provider secrets, credentials, unrestricted payloads or implementation-only values into normal operator UI.

## Files

Use only real persisted files/assets/artifacts already linked to the run.

Do not add a new storage model.

## Visual hierarchy

At desktop >=1440:
- run header and pipeline should dominate the first viewport;
- results should follow closely;
- advanced detail must not dominate;
- use no more than 2 main visual columns by default;
- pipeline/progress should remain readable without horizontal scrolling.

At mobile ~390:
- one vertical flow;
- stage progression adapts cleanly;
- results stack;
- tabs may become a horizontally scrollable tab row only if no page overflow is created, otherwise use disclosure/select pattern;
- controls remain reachable.

## Strict boundaries

Content Run must not include:
- caption publishing editor;
- final platform selector for publishing;
- schedule date/time editor;
- Publish button;
- Review Approve/Reject buttons.

It may link to:
- Review;
- Production;
- Library;
- Calendar where relevant.

## Existing contract to preserve

From `docs/CONTENT_RUN_V1.md`:
- Content Run is `ContentSession(kind="content_run")`;
- request + jobs remain canonical;
- progress is computed from canonical jobs/slots/assets/ReviewOptions;
- no Post is created by a run;
- controls remain pause/resume/cancel only where safe;
- restart/replay/idempotency behavior remains unchanged;
- no provider publish authority is introduced;
- tenant/profile ownership remains canonical.

## CSS ownership

The migrated Content Run surface must own its primary presentation.

Do not:
- solve local layout through AppShell CSS;
- add another global override layer;
- add `!important` to defeat existing CSS.

Retire obsolete Content Run-specific legacy rules when their final consumer is replaced.

## Acceptance

The rendered screen must clearly read as:
- execution-first;
- pipeline-aware;
- result-aware;
- operator-readable;
- diagnostics-secondary;
- no publishing/scheduling/review-decision surface.
