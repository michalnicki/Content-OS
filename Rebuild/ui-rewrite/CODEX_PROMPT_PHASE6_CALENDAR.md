# Codex Prompt — UI Rewrite Phase 6: Calendar / Planner

Work only on **Phase 6: Calendar / Planner**. Do not start Brand, Integrations, Settings, Analytics, legacy retirement or final visual convergence.

## Start

1. Read `AGENTS.md`.
2. Read:
   - `docs/CODEX_WORKFLOW.md`
   - `docs/ui/UI_REWRITE_SPEC_V2.md` section 4.4
   - `Rebuild/ui-rewrite/CALENDAR_PHASE6_REFERENCE.md`
3. Confirm you are on branch `feat/ui-rewrite-phase-6-calendar`.
4. Before editing, fetch current `dev` and verify no newer merged/open work overlaps Calendar. If overlap exists, reconcile scope before implementation.

## Goal

Migrate the existing Calendar / Planner to the approved **B + D** direction using current canonical backend/state.

Required:
- visual editorial calendar is the dominant surface;
- real media thumbnails where available;
- profile/platform/human-readable status visible at a glance;
- unscheduled/backlog work in the same planning context;
- preserve existing 7/14/month behavior unless a responsive presentation change is clearly better;
- preserve existing safe drag/drop/scheduling semantics only;
- contextual item detail;
- Post/history remains reachable but secondary;
- desktop >=1440 and mobile ~390 with no horizontal page overflow.

Do not:
- create a second calendar/planner model;
- add browser-only workflow authority;
- bypass Review/publishing/provider policy;
- redesign other screens;
- add another global override layer;
- introduce new architectural `!important`;
- add unrelated features.

## Implementation ownership

Create Calendar-owned presentation and retire only Calendar-specific legacy selectors that no longer have consumers. Preserve shared legacy styles still used by unmigrated screens.

Normal operator UI should use human labels. Raw enums/diagnostics belong in Developer/Advanced.

## Validation and persistence

This is **one screen only**.

When the Calendar checkpoint is healthy:
1. run the smallest targeted Calendar/UI checks;
2. run syntax/compile checks relevant to touched files;
3. run `bash scripts/codex_preview.sh`;
4. inspect real rendered Calendar at 1440px and ~390px;
5. update `scripts/ui_smoke.py` only for intentional Calendar behavior;
6. commit;
7. **push immediately** to `feat/ui-rewrite-phase-6-calendar`;
8. verify the remote branch contains the commit;
9. run full `bash scripts/codex_check.sh` and relevant UI smoke;
10. push any final validation fixes.

Do not continue into Phase 7 after Phase 6 is complete.

If the task starts growing beyond ~500–700 changed lines or 8–10 files, stop and verify scope before adding more.

Report final branch SHA, files changed, targeted checks, full checks, desktop/mobile verification, and any follow-up that is outside Phase 6.
