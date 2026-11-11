# Analytics — approved A + B implementation reference

Status: APPROVED / binding for Phase 10
Updated: 2026-11-11

Approved direction: **A + B**

## Product role

Analytics must answer two questions in order:

1. What happened?
2. Which content/platform drove it?

Strategy/research evidence is useful, but it is secondary to clear performance understanding.

## Existing canonical data

Reuse current analytics and history infrastructure:
- `app/services/analytics_service.py`;
- `visuals.js::renderAnalyticsDashboard()`;
- Facebook history read/sync flow;
- existing KPI, theme, weekly, business funnel, research and strategy evidence data.

Do not invent metrics or claim unavailable provider data.

## A contribution: performance overview

Top of page:
- date range;
- compact KPI summary;
- primary performance trend;
- platform/profile context;
- concise insight only when supported by real data.

Use a small number of meaningful metrics. Avoid a vanity-metric wall.

## B contribution: content performance

Primary drilldown:
- best-performing content visible with media thumbnail;
- ranked content-performance list/table;
- key metrics per item;
- format/platform;
- published date;
- ability to open the underlying content where possible.

This is more important than a large generic strategy-evidence panel.

## Platform breakdown

Where data supports it:
- filter or breakdown by platform;
- preserve read-only limitations/degraded-field messaging;
- clearly distinguish unavailable metrics from zero.

## Strategy/research context

Retain useful:
- strategy impact;
- research signals/trends;
- AI insight/evidence.

But move these below primary performance/content analysis or into contextual/secondary sections.

Do not present model interpretation as measured fact.

## Creator-business funnel

The existing creator-specific business funnel may remain available for the private creator profile/context, but it must not dictate the default commercial Analytics layout.

## Empty/degraded states

Explicitly support:
- no connected analytics source;
- connected but no historical data;
- provider returned degraded fields;
- partial platform data;
- sync/read error with previously persisted data retained.

## Mobile

- KPI summary compact;
- trend readable without horizontal overflow;
- content ranking becomes stacked rows/cards;
- platform filter remains reachable;
- strategy/research context moves lower in flow.

## CSS ownership

Current Analytics styling is heavily legacy Product UI.

Phase 10 should establish dedicated Analytics ownership and retire only Analytics-specific legacy selectors.

## Acceptance

- overview + trend clear in first viewport;
- top content/per-content ranking easy to find;
- platform filtering/breakdown present where supported;
- no fake metrics;
- strategy/research secondary;
- creator-specific funnel not leaked into ordinary profile UX.
