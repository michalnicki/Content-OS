# UI Rewrite — next screens audit

Updated: 2026-11-11
Status: PREPARATION ONLY / no implementation

This audit prepares the screens after Wave 2 so later Codex sessions spend their budget on implementation rather than rediscovering current ownership.

## Calendar / Planner

Current implementation:
- markup: `app/templates/dashboard.html#calendarView`
- primary rendering/interaction: `app/static/visuals.js`
  - `renderVisualCalendar`
  - `refreshTerminarzCalendar`
  - `renderScheduleList`
  - calendar item detail / drag/drop helpers
- data refresh orchestration: `app/static/app.js`
- presentation spread across legacy `product-ui.css`, global styles and operator overrides.

Current product behavior already includes:
- 7-day / 14-day / month modes;
- thumbnails;
- status-aware calendar items;
- approved/scheduled item drag eligibility;
- Post/history tab;
- Meta history sync;
- post-status filtering;
- calendar range loading across months.

Migration consequence:
Do not replace the existing calendar model. Phase 6 is mainly hierarchy/presentation consolidation plus adding the approved unscheduled backlog in the same planning context using existing canonical state where available.

## Brand

Current implementation:
- markup: `dashboard.html#brandView`
- load/save/preview: `app/static/ui-interactions.js`
  - `openProfileEditor`
  - `saveProfileEditor`
  - `syncBrandPreview`
- canonical API: `/api/profiles/{id}/brand-kit`
- presentation partly depends on `operator-ui.css` routed-workspace overrides.

Current editable Brand Kit:
- category;
- website;
- tagline;
- primary/secondary/accent colors;
- heading/body font;
- brand voice;
- logo path.

Migration consequence:
Phase 7 must extend/reorganize the existing Brand Kit surface, not invent a second brand model. Missing approved concepts such as content pillars, target audience and reference assets should first be mapped to existing canonical profile/Brand data before any new persistence is considered.

## Integrations

Current implementation:
- shares `settingsView` with Settings but has durable route `#/integrations`;
- routing selects `systemTarget=connections`;
- `app.js::loadIntegrations()` reads:
  - `/api/integrations`
  - `/api/provider-connections?profile_id=...`
  - `/api/readiness`
  - `/api/system/health`
  - `/api/publication/unknown?profile_id=...`
- existing provider/status renderers remain canonical.

Migration consequence:
Phase 8 should create a visually distinct Connections Hub and integration-detail experience while reusing the existing Settings-backed view/state and provider APIs. Do not create a second integrations state model merely to get a separate layout.

## Settings

Current implementation:
- `dashboard.html#settingsView`;
- `app.js::setSystemTab()`;
- Appearance, updates, profile policy, readiness/system health and diagnostics are mixed in the same DOM;
- `operator-ui.js::installSettings()` injects UI scale/background/developer controls at runtime;
- Developer visibility is also enforced through `operator-ui.css`.

Migration consequence:
Phase 9 should make Basic vs Advanced/Developer separation structural rather than depending on scattered runtime-injected controls. Preserve the same preferences and system APIs unless a concrete blocker is found.

## Analytics

Current implementation:
- markup: `dashboard.html#analyticsView`
- main render: `app/static/visuals.js::renderAnalyticsDashboard()`
- Facebook history/read-only refresh: `app/static/facebook-history-ui.js`
- backend: `app/services/analytics_service.py`
- current surface mixes:
  - KPI overview;
  - AI insight;
  - business funnel for creator profile;
  - strategy summary;
  - research/trend radar;
  - strategy impact/evidence;
  - topic and weekly performance sections.

Migration consequence:
Phase 10 should prioritize performance overview + content-level performance. Strategy/research evidence remains useful but must become secondary to the question: what happened, which content drove it, and how does performance differ by platform/content.

## Shared legacy risk

The screens above still depend materially on `product-ui.css`, `operator-ui.css`, global `styles.css`, and shared markup in `dashboard.html`.

During each migration:
- inspect the exact selectors consumed by the target screen;
- move target-screen presentation ownership into a dedicated stylesheet/component layer;
- remove only obsolete target-screen overrides;
- do not mass-delete shared legacy CSS before its final consumer is migrated;
- do not solve cascade conflicts with a new final override layer.
