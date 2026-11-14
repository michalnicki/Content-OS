# Brand — approved B implementation reference

Status: APPROVED / binding for Phase 7
Updated: 2026-11-11

Approved direction: **B only**

## Product role

Brand defines who the profile/brand is and how content should feel.

It is not an operational dashboard and must not contain performance statistics.

## Existing canonical state

Reuse the existing profile + Brand Kit APIs and editor flow.

Current Brand Kit already supports:
- category;
- website;
- tagline;
- primary/secondary/accent colors;
- heading/body fonts;
- brand voice;
- logo/reference path.

Do not create a parallel Brand model because the approved UI is richer.

Before adding persistence for a missing field, inspect existing profile/Brand/strategy models and extend the canonical representation only if the field is truly absent and required.

## Approved composition

One calm identity workspace organized around:

### Voice
- tone of voice;
- messaging guidance;
- tagline / positioning;
- examples or guidance where canonical data exists.

### Visual identity
- logo;
- palette;
- typography;
- visual direction;
- preview that demonstrates the system rather than fake analytics.

### Content pillars
- clear editable strategic pillars/topics when canonical storage exists or can be safely extended;
- no generated KPI counts.

### Target audience
- audience definition/guidance;
- geography/language/persona context where canonical state exists.

### Reference assets
- selected Library assets used as brand/visual references;
- contextual visual grid rather than raw URL fields where possible;
- preserve provenance and Asset identity.

## Explicitly prohibited

- engagement metrics;
- publishing counts;
- recent activity;
- performance charts;
- content-run operational status;
- analytics cards.

## Existing editor migration

The current routed `profile-editor-card` is acceptable as a data source/behavior foundation but not as the final composition.

Phase 7 should remove dependence on routed modal-like overrides and give Brand its own dedicated page layout.

## Mobile

- sections stack;
- palette/font/reference controls remain touch friendly;
- preview remains usable but secondary to editing;
- reference-asset selection uses Library picker/sheet rather than tiny inline grids.

## Acceptance

The page should answer:
- who are we;
- how do we speak;
- how should we look;
- what do we talk about;
- who are we talking to;
- what references define the style.

It should not answer how the account performed.
