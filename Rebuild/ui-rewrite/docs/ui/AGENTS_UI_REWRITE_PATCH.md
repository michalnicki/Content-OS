# Patch to add to AGENTS.md for the UI rewrite

Add the following block near the beginning of the existing `## UI rules` section.

```md
### UI Rewrite V2 — precedence rule

For UI rewrite work, read these files before modifying frontend presentation:
- `docs/ui/UI_REWRITE_SPEC_V2.md`
- `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`
- `docs/ui/UI_REFERENCE_MANIFEST.md`
- `docs/ui/UI_IMPLEMENTATION_PLAN.md`
- `docs/ui/UI_ACCEPTANCE_CHECKLIST.md`

These documents contain later explicit product decisions and supersede older UI-only guidance where they conflict, including the previous Tinder/swipe Review interaction and older navigation/visual-layout assumptions.

They do NOT supersede Human Review as the approval boundary, publishing safety, tenant/profile isolation, provider write restrictions, provenance/identity rules, or canonical backend architecture.

During this rewrite Codex is an implementer, not a product designer. Approved screen direction is frozen. Do not substitute layouts, reintroduce rejected variants, hardcode the mockup palette, add adjacent dashboards/cards, or create another CSS override layer.
```

Also add a short note at the top of `docs/UI_PRODUCT_PLAN.md`:

```md
> Superseded for current UI rewrite layout/interaction decisions by `docs/ui/UI_REWRITE_SPEC_V2.md` (2026-11-11). Retained as historical product context.
```

And add a short amendment near `CURRENT_MILESTONE.md` section 6:

```md
> UI amendment (2026-11-11): the Human Review boundary remains binding, but the previously described Tinder/swipe interaction is superseded by the approved focused-preview + persistent-queue Review design in `docs/ui/UI_REWRITE_SPEC_V2.md`.
```
