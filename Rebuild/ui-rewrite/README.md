# Content OS UI Rewrite Pack — temporary GitHub handoff

Prepared: 2026-11-11
Status: approved UI direction, temporary repository handoff

This folder exists only so Codex can access the approved UI rewrite package and visual references directly from GitHub while implementation starts. It can be removed after the canonical files are copied to their final repository locations.

## Start here

Use `CODEX_PROMPT.md` with **GPT-5.6 Sol + Medium reasoning**.

The prompt instructs Codex to read this package, copy the canonical documentation to `docs/ui/`, apply the UI precedence note to `AGENTS.md`, and implement **Phase 1 only: UI foundations + App Shell**.

## Contents

- `CODEX_PROMPT.md` — prompt to paste into Codex.
- `docs/ui/UI_REWRITE_SPEC_V2.md` — canonical UI/product specification.
- `docs/ui/UI_REWRITE_AGENT_CONTRACT.md` — binding rules for implementation agents.
- `docs/ui/UI_REFERENCE_MANIFEST.md` — exact approved visual directions.
- `docs/ui/UI_IMPLEMENTATION_PLAN.md` — phased migration/PR plan.
- `docs/ui/UI_ACCEPTANCE_CHECKLIST.md` — desktop/mobile rendered acceptance criteria.
- `docs/ui/AGENTS_UI_REWRITE_PATCH.md` — precedence section to add to root `AGENTS.md` when implementation begins.
- `docs/ui/UI_REFERENCE_MANIFEST.md` — freezes the exact approved visual selections (A/B/C/D). Raster boards remain handoff artifacts and are not required for Phase 1.

## Important

The manifest contains only directions explicitly approved by the product owner. Do not infer layout ideas from older generated alternatives.

The palette shown in references is not frozen. Theme/palette selection remains a separate decision. Structure, hierarchy and interaction direction are normative.
