# Content OS UI Rewrite — Implementation Plan

Status: approved implementation sequence

## Strategy

Replace the presentation system incrementally while preserving current backend/domain behavior.

Do **not** attempt a one-PR rewrite and do **not** delete all legacy CSS before replacement surfaces exist.

Each PR should remain cohesive. If a normal slice exceeds roughly 500–700 changed lines or 8–10 files, verify scope before continuing.

## Phase 0 — Contract landing

Docs/reference-only commit:
- add `UI_REWRITE_SPEC_V2.md`;
- add Agent Contract;
- add selected references;
- add manifest/acceptance plan;
- update `AGENTS.md` with the UI rewrite precedence block;
- mark older UI guidance as superseded where it conflicts.

No product code.

## Phase 1 — UI foundations + App Shell

Scope:
- semantic tokens;
- base typography/spacing/focus rules;
- minimal primitive set needed by shell;
- AppShell/nav/workspace/profile hierarchy;
- responsive desktop/mobile shell;
- theme-token wiring.

Do not redesign feature bodies yet.
Do not add another override stylesheet on top of legacy CSS.
Do not migrate frontend frameworks.

Acceptance: shell works with existing views, desktop/mobile, theme switcher, no duplicate nav.

## Phase 2 — Command Center

Implement A + D direction over real Content Run APIs/state.

No fake KPI cards. No new orchestration engine.

## Phase 3 — Content Run

Implement B + D direction:
- pipeline/progress;
- outputs/results;
- parameters/logs/files/diagnostics tabs.

Strictly no scheduling/publishing/post editor.

## Phase 4 — Review

Implement A + B focused preview + queue.

This phase explicitly replaces the older swipe/Tinder interaction while preserving Review as approval boundary.

## Phase 5 — Library

Implement A + B visual grid + dense browser, then retire Library-specific legacy styling.

## Phase 6 — Calendar / Planner

Implement B + D visual calendar + backlog planning.

## Phase 7 — Brand

Implement B only. No stats/KPIs/activity analytics.

## Phase 8 — Integrations

Implement A hub, then C detail surface.
Preserve OAuth/provider safety and tenant isolation.

## Phase 9 — Settings

Implement A + D category settings + Basic/Advanced separation.
Move diagnostics/developer controls out of normal feature surfaces where possible without changing backend contracts.

## Phase 10 — Analytics

Implement A + B overview + content-performance drilldown.

## Phase 11 — Legacy retirement

After all migrated surfaces no longer consume legacy layers:
- remove dead styles/components;
- remove obsolete override sheets;
- reduce/retire `!important` debt rather than replacing it;
- update stale UI tests;
- verify no legacy selector changes new screens.

## Phase 12 — Final visual convergence + theme round

Only after the structural screen migrations and legacy retirement are stable, perform a full-product visual convergence pass.

This is **not** a cosmetic recolor. Phase 1–11 may leave the product in an intentionally transitional visual state while architecture, hierarchy and screen ownership are migrated.

Required Phase 12 work:
- reconcile AppShell and all migrated screens into one coherent visual language;
- refine typography hierarchy and font roles;
- replace temporary/utility iconography with a coherent icon system;
- refine spacing, radii, borders, surfaces, shadows and control states;
- remove remaining visual traces of the old developer-tool UI where they are not product requirements;
- align density and whitespace with the approved visual concepts;
- prepare multiple coherent theme directions using the semantic token system;
- choose final default/theme set;
- implement final tokens without re-architecting screen layouts;
- compare real desktop/mobile screenshots against the approved concept quality bar.

The approved white/purple concepts are normative for composition, hierarchy, calmness and product-quality level, but not a mandatory literal palette.

Do not consider the UI rewrite visually complete merely because all screens have been structurally migrated and tests are green.

## PR workflow

For every phase/checkpoint:
1. branch from `dev`;
2. inspect current repo state and relevant docs;
3. implement only the phase/checkpoint;
4. run the smallest relevant targeted checks locally/preview;
5. commit the coherent checkpoint;
6. **push immediately and verify the remote branch contains the commit**;
7. only then continue to the next checkpoint in the same Codex session;
8. after the full phase/wave, run `bash scripts/codex_check.sh`;
9. for UI run `bash scripts/codex_preview.sh` and `python scripts/ui_smoke.py`;
10. inspect 1440px+ desktop and ~390px mobile;
11. capture screenshots;
12. compare against selected reference hierarchy;
13. push any final validation/test updates and use CI as final validation;
14. do not merge red CI unless user explicitly accepts an unrelated failure.

A Codex session ending because of usage limits must not leave completed checkpoints only in the cloud workspace. GitHub is the durable checkpoint boundary.
