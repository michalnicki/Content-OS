# Codex prompt — UI Rewrite Phase 2: Command Center

Model: GPT-5.6 Sol
Reasoning: Medium

Repository: `michalnicki/Content-OS`
Base branch: `dev`

Phase 1 is merged into `dev` at commit `99ea78a9068b130380c913237f3cd8d4dcb6f063`.

Create a new feature branch from current `dev`.

## Read first

Read and obey:
1. `AGENTS.md`
2. `docs/CURRENT_MILESTONE.md`
3. `docs/COMMAND_CENTER_V1.md`
4. `docs/ui/UI_REWRITE_SPEC_V2.md`
5. `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`
6. `docs/ui/UI_IMPLEMENTATION_PLAN.md`
7. `docs/ui/UI_ACCEPTANCE_CHECKLIST.md`
8. `Rebuild/ui-rewrite/COMMAND_CENTER_PHASE_2_REFERENCE.md`

The approved visual/product direction for this phase is **Command Center A + D**. The reference document above is binding and translates that selection into an implementation-grade layout contract.

Do not redesign the product direction.

## Scope: Phase 2 only

Rewrite the **Command Center presentation only**.

Do not redesign or refactor:
- Review;
- Library;
- Calendar;
- Brand;
- Integrations;
- Settings;
- Analytics;
- Content Run detail;
- AppShell;
- backend orchestration.

Do not start Phase 3.

## Goal

Turn the existing Command Center from an operational card/form dashboard into the approved A+D direction:

- **A:** prompt-first entry point with a dominant command composer;
- **D:** after runs exist, the central area becomes a working canvas/workspace focused on active/recent execution and results.

The screen must feel like a modern creation/control workspace, not an admin dashboard.

## Preserve existing backend contract

Do not create a second orchestration system.

Reuse the existing:
- Workspace Command Center endpoint;
- POST `/api/content-runs`;
- pause/resume/cancel endpoints;
- ContentSession/PipelineJob-backed state;
- idempotent request-key behavior;
- current tenancy;
- Review-before-publish safety boundary;
- current refresh semantics;
- current PL/EN i18n contract.

Do not add a migration or backend model unless a concrete correctness blocker is proven. UI work should consume the existing persisted state.

## Required UI behavior

### Idle / first-use state

The dominant surface is the command composer.

It must include:
- large brief/prompt textarea;
- target profile selection;
- output type;
- total requested count;
- horizon/start date when relevant;
- one obvious primary Prepare/Create action;
- secondary New Request action;
- quiet explanation that outputs go to Review/Production and are not auto-published.

Do not present those controls as a dense four-column admin form.

### Active run state

When runs exist:
- keep the composer accessible, but reduce its dominance;
- prioritize the active/most recent run in the central workspace;
- make current stage/progress visually obvious;
- show produced / Review-ready / gaps;
- show valid Pause/Resume/Cancel controls only when backend permits;
- keep per-profile allocation and warnings secondary;
- keep diagnostics collapsed and Advanced.

### Secondary information

Needs Attention, Review, Production, Calendar, Autonomy, System/Connections, Research and Learnings may remain available, but they must not become a grid of equal KPI cards.

Use restrained sections/list rows and prioritise actionable state.

No fake metrics, no decorative cards.

## CSS migration rule

The new Command Center must own its styles cleanly.

Inspect:
- `app/static/command-center.css`
- Command Center-specific rules currently present in `app/static/operator-ui.css`

Retire/remove the Command Center-specific legacy overrides from `operator-ui.css` when the new screen replaces them.

Do NOT:
- add a later global override stylesheet;
- use `!important` to win the cascade;
- modify AppShell styles to solve Command Center-local problems.

Prefer semantic tokens from `ui-foundations.css`.

## JS rule

Adapt `command-center.js` only as needed to produce the new markup/hierarchy.

Preserve:
- existing API calls;
- refresh/in-flight behavior;
- draft persistence;
- request-key safety;
- action permissions;
- error/recovery behavior;
- no blind retry of ambiguous POST;
- no external provider writes.

Do not synthesize operational state in the browser.

## Responsive

Verify:
- desktop >=1440 px;
- mobile around 390 px.

Mobile:
- composer first;
- no horizontal form grid;
- primary action easy to reach;
- run workspace becomes one vertical flow;
- secondary sections stack cleanly;
- diagnostics use disclosure;
- no tiny text.

## Tests

Classify failures before changing code.

If a smoke test assumes the intentionally retired Command Center layout, update the stale test.

Do not restore the old card grid solely to satisfy smoke.

Add/adjust Command Center browser checks for:
- idle prompt-first layout;
- active run state;
- progress/Review-ready/gaps;
- pause/resume/cancel state;
- persistent draft across refresh;
- error/recovery state;
- mobile no-overflow;
- diagnostics secondary/collapsed;
- no accidental publishing/Review actions on Command Center.

## Validation

Before push:
1. run focused Command Center tests;
2. run `bash scripts/codex_check.sh`;
3. run `bash scripts/codex_preview.sh`;
4. run `python scripts/command_center_smoke.py`;
5. run `python scripts/ui_smoke.py`;
6. inspect actual Chromium rendering at 1440 px and ~390 px;
7. inspect browser console;
8. capture screenshots;
9. compare rendered hierarchy to `COMMAND_CENTER_PHASE_2_REFERENCE.md`.

Use CI only as final validation.

## Scope guard

If implementation grows beyond roughly 500–700 changed lines or 8–10 files, stop and verify that scope has not expanded.

Do not make adjacent improvements.

## Completion report

When finished, report:
- branch;
- commits;
- exact files changed;
- which legacy Command Center CSS was retired;
- how the new A+D hierarchy is implemented;
- desktop/mobile visual verification;
- focused test results;
- repository checks;
- CI state;
- any follow-up findings.

Do not merge the PR yourself.

Stop after Phase 2.
