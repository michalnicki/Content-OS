# Codex prompt — Content OS UI Rewrite Phase 1

**Model:** GPT-5.6 Sol  
**Reasoning:** Medium

Do not escalate to High or another model unless you can name a concrete technical blocker that Medium cannot resolve, show evidence for it, and explain why decomposition/debugging is insufficient.

---

I explicitly authorize the Content OS UI rewrite as the next implementation task and intentionally override the active milestone's “unrelated UI redesign” non-goal for this bounded UI rewrite work. This is a deliberate milestone-scope override for the UI presentation layer only.

This authorization does **not** override Human Review as the approval boundary, publishing safety, tenant/profile isolation, provider write restrictions, provenance/identity rules, or canonical backend architecture.

Repository: `michalnicki/Content-OS`
Base branch: `dev`

## Before coding

Read and obey `AGENTS.md` first. Then read, in this order:

1. `docs/CURRENT_MILESTONE.md`
2. `docs/PRODUCT_CONTRACT.md`
3. `docs/MARKETING_OS_NORTH_STAR.md`
4. `docs/EXECUTION_PLAN.md`
5. `docs/UI_PRODUCT_PLAN.md`
6. the complete temporary rewrite package already committed on `dev` under `Rebuild/ui-rewrite/docs/ui/`:
   - `Rebuild/ui-rewrite/docs/ui/UI_REWRITE_SPEC_V2.md`
   - `Rebuild/ui-rewrite/docs/ui/UI_REWRITE_AGENT_CONTRACT.md`
   - `Rebuild/ui-rewrite/docs/ui/UI_REFERENCE_MANIFEST.md`
   - `Rebuild/ui-rewrite/docs/ui/UI_IMPLEMENTATION_PLAN.md`
   - `Rebuild/ui-rewrite/docs/ui/UI_ACCEPTANCE_CHECKLIST.md`
   - `Rebuild/ui-rewrite/docs/ui/UI_REFERENCE_MANIFEST.md`, which freezes the approved A/B/C/D visual selections. Phase 1 must not redesign feature screens and therefore does not depend on raster mockups.

The new `UI_REWRITE_SPEC_V2.md` contains later explicit product decisions. For UI layout/interaction it supersedes older UI-only guidance where there is a conflict. It does not supersede backend/safety invariants.

The temporary package is already in the repository. At the start of this task, copy the canonical rewrite docs from `Rebuild/ui-rewrite/docs/ui/` into final `docs/ui/` paths, then apply the root `AGENTS.md` precedence patch described in `Rebuild/ui-rewrite/docs/ui/AGENTS_UI_REWRITE_PATCH.md`. Do not delete the temporary `Rebuild/ui-rewrite/` folder in this PR; cleanup will be a later explicit task.

## Scope: Phase 1 only

Create a feature branch from current `dev` for **UI foundations + App Shell only**.

Do not implement the full rewrite and do not redesign individual feature screens yet.

Implement only:
- semantic theme tokens;
- base typography/spacing/focus rules;
- the minimal reusable primitives needed by the shell;
- the new AppShell/navigation hierarchy;
- workspace/profile context placement;
- responsive desktop/mobile shell behavior;
- theme-token wiring so the existing/default theme can work without hardcoding the mockup's purple palette.

Feature bodies may be adapted only as needed to render safely inside the new shell. Their actual redesign belongs to later phases.

## Hard constraints

- Do not create another global “v2 polish” stylesheet that wins through cascade order or `!important`.
- Do not add a new frontend framework solely because this is a rewrite.
- Do not broad-refactor backend services or state models.
- Do not invent new navigation destinations or product modules.
- Do not delete Ads/other existing capabilities that are outside this visual round; preserve their current route/capability until separately designed.
- Do not reintroduce the old Tinder/swipe Review concept in any shell decisions.
- Do not expose provider/job/debug details in normal navigation.
- Do not hardcode purple/light/dark visual values from the generated references.
- Target zero new architectural `!important` rules.
- If a legacy smoke test asserts UI intentionally removed/moved by this shell change, classify it as stale and update the test. Do not restore obsolete UI just to pass it.
- Scope is frozen to Phase 1. Record unrelated findings as follow-ups.
- If the task grows beyond roughly 500–700 changed lines or 8–10 files, stop and verify scope has not expanded before continuing.

## Required implementation behavior

Inspect the current frontend and the actual CSS loading order before deciding the migration mechanics. Use existing technology unless a concrete blocker exists.

The new shell must establish this operator hierarchy:

Primary:
- Command Center
- Review
- Calendar / Planner
- Library
- Analytics
- Brand

Secondary:
- Integrations
- Settings

Contextual only:
- Content Run detail
- integration detail
- Developer/Advanced diagnostics

Do not remove currently implemented out-of-round modules; keep them reachable by the least disruptive existing/secondary route until their dedicated UI is approved.

## Validation

Use CI as validation, not as the debugger.

Before push:
1. start the closest local/cloud preview;
2. inspect the real rendered shell at desktop >= 1440 px;
3. inspect mobile around 390 px;
4. verify only one appropriate navigation is visible per breakpoint;
5. verify theme switching/token application;
6. inspect browser console;
7. run targeted tests;
8. run `bash scripts/codex_check.sh`;
9. run `bash scripts/codex_preview.sh`;
10. run `python scripts/ui_smoke.py`;
11. capture/inspect the generated desktop/mobile screenshots.

Do not declare success based only on source code or green syntax checks.

## Completion report

When Phase 1 is complete, report:
- branch and commit(s);
- exact files changed;
- CSS migration approach used and why it avoids another override layer;
- what was visually verified on desktop/mobile;
- test/smoke results;
- any stale tests intentionally updated;
- any unrelated findings recorded for later;
- whether the branch is ready for review/PR.

Stop after Phase 1. Do not start Command Center or another screen in the same task.
