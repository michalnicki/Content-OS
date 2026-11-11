# Command Center Phase 2 — Approved A+D implementation reference

Status: APPROVED / binding for Phase 2
Updated: 2026-11-11

This document translates the approved visual direction **A + D** into an implementation-grade layout contract so Codex does not invent a new screen.

It supplements `docs/ui/UI_REWRITE_SPEC_V2.md` and `docs/COMMAND_CENTER_V1.md`.

## Product role

Command Center is the primary operator entry point for expressing intent and then observing/working with the resulting Content Run state.

It is NOT:
- a KPI dashboard;
- an analytics screen;
- a publishing screen;
- a replacement for Review;
- a second orchestration engine.

## Approved composition

### Initial state

The first visual priority is the command composer.

Desktop hierarchy:

1. Page/context header from the new AppShell.
2. Large central command composer.
3. Compact contextual controls directly associated with the command.
4. Secondary operational state below the composer.

The composer should feel visually closer to a modern AI creation workspace than a classic admin form.

### Composer

Required:
- large brief/prompt textarea as the dominant element;
- one primary action: Prepare/Create run;
- compact controls for:
  - target profile(s);
  - output type;
  - total requested count;
  - horizon/start date when relevant;
- advanced/less-common controls visually secondary;
- explanatory Review-before-publish boundary visible but quiet;
- validation/error state local to the composer;
- preserve current idempotent request-key behavior.

Do not render the existing controls as four equal form columns dominating the page.

### Active / result state

Once one or more Content Runs exist, the central workspace should transition from prompt-first to **prompt + working canvas**.

Main area:
- active/recent run cards or panels;
- strong run title/brief;
- stage/progress visually obvious;
- produced / Review-ready / gaps visible;
- per-profile allocation secondary;
- actions Pause/Resume/Cancel only where the backend says they are valid;
- diagnostics collapsed by default and clearly Advanced.

The screen should prioritize the run currently in progress or most recently updated.

### Secondary operational information

Below or beside the primary run workspace, show only information that helps the operator decide what to do next:
- Needs attention / blockers;
- Review waiting;
- Production waits;
- near-term calendar state;
- autonomy/publishing policy;
- research signals;
- system/provider attention.

These are not equal KPI cards. Use restrained sections/list rows with clear hierarchy.

### What must NOT appear

- decorative counts without action value;
- fake demo KPIs;
- giant card grid where every data source has equal weight;
- raw job payloads in normal view;
- provider internals in normal view;
- analytics-style charts;
- publishing/scheduling controls;
- Review approve/reject actions;
- new AI agent/chat architecture.

## Desktop layout target

At >=1440 px:
- composer should occupy the dominant readable width;
- main working area should remain comfortably centered;
- active run workspace may use a 2-column layout only when it improves readability;
- diagnostics should never force the main surface wider;
- avoid >3 major visual columns.

## Mobile target

Around 390 px:
- composer remains first;
- primary action remains immediately reachable;
- controls stack cleanly;
- no horizontal form grid;
- operational sections collapse into a single vertical flow;
- diagnostics/details use disclosure patterns;
- no tiny text or compressed dashboard cards.

## Existing backend/UI contracts to preserve

From `docs/COMMAND_CENTER_V1.md`:
- one aggregated GET refresh;
- refresh every 8 seconds only while active/visible;
- preserve composer draft and expanded diagnostics;
- no demo fallback state;
- workspace scope;
- existing POST /api/content-runs contract;
- existing pause/resume/cancel endpoints;
- current idempotent request-key handling;
- no external publish writes;
- Review remains downstream approval gate;
- current tenancy and provider boundaries;
- existing PL/EN i18n behavior.

## Migration constraint

This phase should replace the old Command Center presentation cleanly.

Prefer:
- rewriting `command-center.css`;
- minimally adapting `command-center.js` rendering markup;
- reusing the existing endpoint and domain state.

Do not create a new global stylesheet or introduce new AppShell overrides.

The old `operator-ui.css` contains Command Center presentation overrides. Remove or retire Command Center-specific rules from that legacy layer when the new screen owns them, rather than counter-overriding them from a later file.

## Acceptance

The rendered screen should clearly read as:
- prompt-first when idle;
- active-workspace-first when a run exists;
- operationally informative without becoming a dashboard wall;
- consistent with the new AppShell;
- usable at 1440 px and 390 px.
