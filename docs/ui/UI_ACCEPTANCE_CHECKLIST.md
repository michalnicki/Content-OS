# Content OS UI Rewrite — Acceptance Checklist

Use this checklist for every UI rewrite PR.

## Common acceptance

### Migration-stage vs final visual acceptance

For Phases 1–11, a screen can pass structural migration acceptance while the whole product is still visually transitional. Passing tests, responsive checks and hierarchy review does **not** freeze the current typography, iconography, component styling or theme treatment.

The UI rewrite is not visually complete until the final convergence round verifies that the real rendered product:
- reaches the approved concept quality bar;
- feels like one commercial product rather than a developer tool;
- has coherent typography, iconography, spacing, controls and surfaces;
- no longer shows obvious old-generation styling on migrated primary surfaces;
- is reviewed on real desktop/mobile screenshots, not source code alone.

- [ ] Scope matches one phase from `UI_IMPLEMENTATION_PLAN.md`.
- [ ] No unrelated product/backend refactor.
- [ ] No new parallel state model/engine.
- [ ] No new global CSS override layer.
- [ ] No accidental dependency on unselected reference variants.
- [ ] No hardcoded palette that blocks theme switching.
- [ ] Normal UI contains no unnecessary raw technical diagnostics.
- [ ] Loading/empty/error/working states are explicit.
- [ ] Browser console has no relevant startup/runtime errors.
- [ ] Desktop rendered and inspected at >= 1440 px.
- [ ] Mobile rendered and inspected around 390 px.
- [ ] No duplicate desktop/mobile navigation.
- [ ] `bash scripts/codex_check.sh` passes.
- [ ] `bash scripts/codex_preview.sh` used for rendered validation.
- [ ] `python scripts/ui_smoke.py` passes or stale assumptions are intentionally updated.
- [ ] Screenshots captured and reviewed.
- [ ] CI green when required.

## Screen-specific acceptance

### Command Center
- [ ] Initial hierarchy is prompt-first.
- [ ] Context controls do not dominate the prompt.
- [ ] Active run/progress is real persisted state.
- [ ] Conversation remains the dominant screen with and without active runs; results/progress canvas lives in Production / Content Run.
- [ ] No workspace, continuation, diagnostics or run dashboard sections inside Command Center.
- [ ] Quick prompts prefill the conversation, not production; a separate explicit control opens Content Run.
- [ ] No fake KPI dashboard.

### Library
- [ ] Visual grid is default.
- [ ] Dense browsing mode exists where required.
- [ ] Filters/search are accessible without dominating media.
- [ ] Detail metadata is secondary/contextual.

### Review
- [ ] Queue is persistent and obvious.
- [ ] Selected item has dominant preview.
- [ ] Reject / Request changes / Approve are explicit.
- [ ] No swipe/Tinder interaction.
- [ ] No feed/bulk approve as default.
- [ ] Approval boundary remains intact.

### Calendar / Planner
- [ ] Content previews are visible in calendar.
- [ ] Backlog/unscheduled work is accessible in planning view.
- [ ] Drag/drop behavior respects existing scheduling safety.

### Brand
- [ ] Tone of voice visible/editable.
- [ ] Visual identity visible/editable.
- [ ] Content pillars visible/editable.
- [ ] Target audience visible/editable.
- [ ] Reference assets visible/manageable.
- [ ] No statistics/KPIs/performance/activity cards.

### Integrations
- [ ] Hub clearly shows connection state.
- [ ] Selecting an integration opens detail view.
- [ ] No raw secrets required for ordinary commercial OAuth UX.
- [ ] Advanced diagnostics remain secondary.

### Settings
- [ ] Categories are predictable.
- [ ] Basic operator settings remain simple.
- [ ] Advanced/Developer controls are separated.

### Analytics
- [ ] Overview trend/KPIs are clear.
- [ ] Best content/per-content performance is accessible.
- [ ] Platform breakdown/filtering is available.
- [ ] No vanity-metric wall.

### Content Run
- [ ] Pipeline/stages are visible.
- [ ] Outputs/results are visible.
- [ ] Parameters/logs/files/diagnostics are available in advanced detail.
- [ ] No publishing controls.
- [ ] No scheduling controls.
- [ ] No post-editor surface.
