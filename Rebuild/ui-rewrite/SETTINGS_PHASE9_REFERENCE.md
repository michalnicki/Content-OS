# Settings — approved A + D implementation reference

Status: APPROVED / binding for Phase 9
Updated: 2026-11-11

Approved direction: **A + D**

## Product role

Settings is predictable product configuration.

It should not be a dump of every operational/system object in Content OS.

## Existing state to preserve

Current Settings contains:
- appearance/theme;
- UI scale/background preferences;
- update behavior;
- profile policy;
- readiness/system health;
- Developer View;
- technical/advanced controls.

Integrations has its own durable route and must remain conceptually separate even if both still share underlying DOM/state during migration.

## A contribution: category settings

Desktop:
- simple category navigation/rail;
- one focused settings category at a time;
- readable forms;
- descriptions only where they help a decision;
- clear Save/apply state.

Suggested normal categories based on current canonical functionality:
- Appearance;
- Updates;
- Profile / operating policy;
- Notifications/preferences if real state exists.

Do not invent empty categories.

## D contribution: Basic vs Advanced/Developer

Advanced/Developer must be structurally separated.

Move here, where appropriate:
- Developer View toggle;
- raw model/runtime configuration;
- health diagnostics;
- low-level provider/runtime details;
- technical paths/IDs;
- debug-only controls.

Normal Settings must remain usable by a nontechnical operator.

## Runtime-injected settings

Current `operator-ui.js::installSettings()` injects scale/background/developer controls into the page at runtime.

Phase 9 should migrate these into explicit Settings-owned markup/components while preserving the same preference keys/behavior. Do not create duplicate preference state.

## System health

Health/readiness is useful, but should not turn Settings into a monitoring dashboard.

Normal UI:
- concise state;
- only blockers requiring configuration.

Advanced:
- detailed runtime/job/provider diagnostics.

## Integrations separation

Do not merge Integrations back into a generic Settings tab just because they currently share `settingsView`.

Routes remain distinct:
- `#/integrations`
- `#/settings`

## Mobile

- category rail becomes list/sheet;
- forms remain single-column;
- Advanced is deliberate and collapsed;
- no horizontally squeezed settings grid.

## Acceptance

- common settings calm and predictable;
- no raw diagnostics in Basic;
- Developer mode clearly separated;
- no duplicate preference implementation;
- refresh/back-forward preserve correct Settings vs Integrations destination.
