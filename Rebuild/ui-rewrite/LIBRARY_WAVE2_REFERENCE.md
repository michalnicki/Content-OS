# Library — approved A + B implementation reference

Status: APPROVED / binding for UI Rewrite Wave 2
Updated: 2026-11-11

This document translates the approved **Library A + B** direction into an implementation-grade contract.

Read with:
- `docs/VISUAL_INTELLIGENCE_V2.md`
- `docs/ui/UI_REWRITE_SPEC_V2.md`
- existing Library/Drive/indexing contracts in the repository.

## Product role

Library is the visual asset workspace.

It answers:
- What media do I have?
- Where did it come from?
- What state is it in?
- Which assets are visually relevant/useful?
- What are the persisted quality/intelligence findings?
- How do I inspect or select an asset?

It is not primarily a metadata table or diagnostics screen.

## Approved composition

### A contribution: visual grid

Default experience:
- visual thumbnails dominate;
- enough thumbnail size to judge media;
- clean spacing;
- concise overlays/badges;
- filters/search secondary to assets;
- selection state obvious;
- asset detail contextual.

### B contribution: production-density browser

Provide or preserve a denser browsing mode suitable for larger libraries.

Dense mode may include:
- smaller thumbnails;
- more assets per viewport;
- source/collection navigation;
- compact metadata;
- efficient multi-selection if existing product behavior supports it.

Dense mode must still remain visual. Do not replace it with a spreadsheet/table.

## Default header/control hierarchy

Primary:
- search;
- source/type filters;
- visual/dense density switch if supported;
- key selection actions.

Secondary:
- advanced intelligence/filter criteria;
- developer diagnostics;
- rarely used maintenance actions.

Avoid a wall of filter controls above the media.

## Asset card

A visual asset item should expose only concise information by default:
- thumbnail;
- selected state;
- media type;
- source/state as needed;
- quality/intelligence status when actionable.

Filename/path/internal IDs should not dominate normal browsing.

## Asset detail

Opening/selecting an asset should expose contextual detail without replacing the whole Library with a database view.

May include:
- larger preview;
- source/provenance;
- tags/metadata;
- persisted Visual Intelligence evidence;
- rubric/model state;
- production/review usage;
- safe actions.

From `docs/VISUAL_INTELLIGENCE_V2.md`, preserve:
- artistic execution/coherence/communication;
- intent/confidence;
- observations/strengths/issues;
- contextual suitability;
- recommended/avoid uses;
- rubric/model/history state;
- explicit waiting/error state for analysis;
- current vs historical distinction.

Do not interpret configured metadata as proof of real model quality.

## Large-library behavior

Do not render all assets at once if current backend/API already supports bounded paging.

Preserve bounded browsing/pagination/load behavior.

The new design must remain usable when the Library grows significantly.

## Sources

Preserve existing source boundaries:
- local/imported;
- Drive;
- generated;
- other canonical sources already supported.

Do not merge source provenance into a generic bucket merely for visual simplicity.

## Intelligence and QA

Library may show Visual Intelligence evidence, but:
- Library does not become the QA authority;
- attractive visual scores do not bypass generated-media QA;
- Library does not create ReviewOptions or Posts;
- explicit re-analysis uses existing indexing/Visual Intelligence APIs.

## Mobile target

At ~390:
- grid remains visual;
- density adapts without unusably tiny thumbnails;
- filters collapse into a sheet/disclosure;
- asset detail remains usable;
- no horizontal page overflow;
- multi-selection actions remain reachable if supported.

## CSS ownership

Library should progressively own its layout through its dedicated Library styles/components.

Retire obsolete Library-specific overrides from global/operator layers where the new screen replaces them.

Do not:
- create another final override stylesheet;
- add `!important` simply to win cascade order;
- change AppShell for Library-local problems.

## Acceptance

The rendered Library should clearly provide:
- visual grid as default;
- dense visual browser for production scale;
- contextual asset detail;
- intact source/provenance;
- intact indexing/intelligence workflows;
- no table-first default.
