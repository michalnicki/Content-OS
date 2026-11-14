# Content OS — Ads Control Plane

Updated: 2026-10-31
Status: backend/UI foundation implemented

## Product goal

Ads is not a clone of Meta Ads Manager, TikTok Ads Manager or Google Ads.

Content OS should decide:
- which existing content deserves a paid test,
- on which platform,
- with what bounded test budget,
- whether the test should scale, pause or remain unchanged,
- how paid results should influence the wider content strategy.

Organic, paid and business/revenue evidence share one strategy loop.

## Domain flow

Organic performance
-> candidate scoring
-> conservative ad-safe policy gate
-> AI recommendation
-> human approval
-> local draft Campaign / AdGroup / Creative
-> platform connector
-> paid performance snapshots
-> revenue / conversions
-> Strategy Engine

## Current modes

OBSERVE
- ingest and show paid data only.

RECOMMEND
- AI can produce recommendations.
- human decides.
- no platform writes.

APPROVE
- AI prepares complete local drafts.
- human approves each change.
- platform write still requires an enabled and proven connector.

AUTOPILOT
- future mode for bounded automatic writes.
- external_writes_enabled must be explicitly enabled.
- connector must independently enforce limits.

Default: RECOMMEND.

## Budget guardrails

Per profile:
- max daily budget,
- max daily test budget,
- max daily budget increase percentage,
- optional max CPA,
- allowed ad platforms,
- ad-safe gate required.

A connector is never allowed to silently raise these limits.

## AI creator / modelka policy

Paid acquisition is stricter than organic publishing.

Currently safe for automatic candidacy:
- STANDARD
- SFW_ACQUISITION

Currently blocked from automatic paid candidacy:
- TEASER
- SUBSCRIBER
- PPV
- CUSTOM

The conservative policy gate also checks:
- copy,
- CTA,
- landing URL,
- saved Vision tags / issues.

This gate is a preflight only. Platform review remains authoritative.

## Recommendation evidence

Current recommendation scoring can use:
- organic views,
- saves,
- shares,
- follows,
- AI asset quality,
- attributed USD revenue.

A post without actual performance/revenue evidence is not promoted just because AI thinks it looks good.

Meta and TikTok recommendations require an attached media asset.

## Approval behavior

APPROVE does not immediately spend money.

It materializes:
- AdCampaign(status=DRAFT)
- AdGroup(status=DRAFT)
- AdCreative(status=DRAFT)

and records an AdActionLog.

This creates a stable contract for future Meta/TikTok/Google write adapters.

## Paid feedback loop

AdPerformanceSnapshot stores:
- impressions,
- clicks,
- spend,
- conversions,
- revenue,
- currency.

Strategy Engine receives a confidence-gated paid signal by content theme.

Paid data starts with a small weight and gains confidence only after multiple snapshots.
One lucky conversion cannot take over the content strategy.

## Platform connector contract

Each connector must implement the same conceptual operations:
- discover/connect ad account,
- validate account permissions,
- create campaign from approved local draft,
- create ad group/ad set,
- upload/map creative,
- pause/resume,
- update budget inside guardrails,
- ingest performance,
- reconcile ambiguous remote writes,
- expose policy/account errors.

Writes must be idempotent where possible and every write must create/update AdActionLog.

## External write activation checklist

Before enabling writes for a platform:
1. Read-only account connection works.
2. Performance ingestion is stable.
3. Local draft -> remote campaign works in a test/sandbox account.
4. Duplicate protection is proven.
5. Budget hard limits are tested.
6. Policy failures are surfaced without retry loops.
7. Pause/kill switch is tested.
8. Human approval mode runs successfully before Autopilot.

## Current implementation

Implemented:
- Ads domain models.
- Ads policy and budget guardrails.
- Conservative ad-safe preflight.
- Organic + revenue candidate scoring.
- Recommendation generation.
- Human approve/reject flow.
- Local draft campaign/group/creative materialization.
- Paid performance ledger.
- Paid performance -> Strategy Engine feedback.
- Ads product UI.
- Action logging.
- API foundation.

Not implemented yet:
- real Meta Ads write adapter,
- real TikTok Ads write adapter,
- real Google Ads write adapter,
- automatic account discovery,
- automated budget scaling,
- real platform policy status ingestion.

External writes remain OFF by design.
