# Slice G — Command Center v1

Base: `dev` `7fa4004d2f68bcf2aa9ff99b1b2db5746c0a6a12`.
Active milestone: Rolling Autonomy / Content Orchestration.

## Boundary and audit

The existing `#commandView`, workspace endpoint and `command_center.build` are upgraded.
There is no new Run, queue, scheduler, agent, database migration or workflow authority.
Wave 1 workspace/profile/policy, campaign, pipeline, provider, readiness and analytics keys
remain compatible. Campaign/provider item collections are now bounded; campaign total is
counted separately. Review remains the default home and the human decision boundary.

Previously the view mixed live counters with hard-coded Review counts, campaigns, coverage
and future capabilities. Those operational demo cards are removed. The separate, labelled
Campaigns/Creative/Video showcase views are unchanged. Their showcase hydration no longer
fetches Command Center. Nothing from the docs-only future-media-template work is modified.

## Run creation and controls

The translation-first PL/EN composer sends the existing `POST /api/content-runs` contract:
brief, 1–10 active Workspace target IDs, **1–20 outputs total**, horizon 1–90 days,
existing social-candidate/text-artifact output type, optional start date and request key.
No LLM parses controls. Canonical profile-default Identity resolution remains downstream;
this slice does not add character selection or generation execution.

Before submission, the normalized body and a UUID request key are persisted in browser
local storage under the Workspace. Same body/retry/reload reuses the key; an intentional
“New request” rotates it on the next submit. Changed bodies get distinct keys. Submission
is guarded in flight. Ambiguous responses keep the key and show a persistent error; there
is no blind automatic POST retry. Storage failure blocks creation with an explanation.
The existing backend enforces durable replay identity and request conflicts. Separate
browser tabs are not a distributed transaction/lock service.

Pause/resume/cancel call existing `/api/content-runs/{id}/{action}` endpoints. Synchronous
RUNNING jobs disable controls; backend race checks remain authoritative. Completed work
has no unnecessary controls. Viewer roles cannot mutate even through direct HTTP calls.

## Persisted sources and bounded projection

- **Runs:** ContentSession roots of kind content_run/content_run_group, active first,
  then recently updated, stable ID tie-break; maximum 20 plus total. Slice F children are
  not duplicated. Existing descriptors supply frozen allocation, per-profile counters,
  calendar warnings, workload, stage and safe job diagnostics. Potential reuse is labelled
  PLANNING_ONLY; executed cross-profile reuse is zero. Prepared/Review-ready never means
  published. Text outputs still waiting in the queue are not falsely labelled failed gaps;
  missing text becomes a blocker after ARTIFACT_PLAN completes/fails. Capacity gaps remain
  explicit. Job details are secondary and expandable.
- **Attention:** current gaps/failures on the displayed non-cancelled runs; bounded open
  production waits; current degraded/expired/reauth/error provider state; autonomy reasons;
  missing planner configuration when runs exist. Successful-retry errors and cancelled
  run errors do not remain open attention items. Maximum 30. Actions open the relevant
  canonical module/profile; run actions expand/scroll to that run. This is not an event log.
- **Review:** exactly the existing feed predicates: one waiting slot with READY option(s)
  counts once; unlinked manual Posts in WAITING_FOR_HUMAN / IN_REVIEW also count. Counts
  include affected profiles and link to Review. No alternate approval API is introduced.
- **Production:** status counts across open ProductionArtifacts, at most 12 recently updated
  (BLOCKED first), persisted blockers and existing still-generation receipts. Scripts waiting
  for recording remain normal human waits. Links open the same Production Board. No Comfy
  discovery/configuration/generation runs on Command Center reads.
- **Autonomy:** existing `ensure_replenishment(dry_run=True)` scope, active-cycle/cooldown and
  planned-horizon threshold; global and profile policy are shown separately. This heuristic
  describes the worker's planned horizon, not approved calendar coverage. Publishing policy
  is independent. Command Center never creates an autonomous cycle during reads.
- **Calendar:** per-profile upcoming 14 audience-local days, approved Posts with an internal
  date, separately APPROVED/SCHEDULED; rejected/archived/undecided/past items excluded. No
  invented percentage or “covered” claim. Zero is a factual gap in dated approved content.
- **Research:** at most 12 stored signals from the last 30 days, newest first, with profile,
  source, observation time, confidence/score when present. These are evidence, not claims
  about proven trends/winners. Opening the view does not fetch research.
- **Learnings:** audit found raw performance, Review feedback and strategy/session snapshots,
  but no canonical persisted *validated learning* representation. The empty state is explicit;
  no advice is generated to fill it and no Performance Memory is introduced.
- **System:** existing health service uses database/environment/path checks only. Exposed
  configuration is boolean, with no local paths or credentials. Provider serialization keeps
  its existing secret-store boundary. No model/provider health HTTP call runs on view open.
  Configuration does not prove connection health, identity quality or GPU acceptance.

Every item collection is bounded; counts are SQL summaries. Profiles/policies intentionally
cover the current Workspace. There are no Library-media scans or all-asset serialization.
The existing single-process SQLite deployment/recovery contract remains unchanged.

## UI and refresh

Command Center is promoted beside Review on desktop and mobile; Review remains the default.
The global profile selector still controls canonical profile modules; Command Center remains
Workspace-wide and does not overwrite the composer's explicit targets on profile changes.

One aggregated GET refreshes every eight seconds while the view/tab is visible. There is
one in-flight guard, no independent card polling, and inactive/hidden views stop polling.
Refresh preserves composer values and expanded diagnostics. An error leaves the last data
visible with an explicit stale warning and the existing persistent operational error dialog.
First load has explicit section loading/error states; empty and unavailable-data states
have text rather than demo fallbacks. User-visible strings have stable i18n keys; other
locales fall back to Polish under the existing contract. No partial global language selector
is introduced. Scoped styles preserve Soft Ember and existing responsive/theme conventions.

## Tenancy and publishing safety

All queries are scoped through current Workspace/Profile ownership. The existing
TenantScopedRoute/current_tenant membership boundary rejects foreign Workspace IDs; existing
Content Run APIs enforce mutating roles and active target ownership server-side. Workspace
provider connections with no profile remain visible within their owning Workspace only.

Reads do not create Posts, ReviewOptions, provider operations, jobs or research. Creating a
run only creates the existing durable request/jobs; completion still feeds QA/Review or
Production. Command Center has no approve/publish/bypass action. No unattended publishing,
provider retry, cross-profile reuse materialization or future Marketing OS module is added.

## Automated/rendered acceptance and remaining real acceptance

Focused regression tests cover projection, tenancy, Wave 1 compatibility, root/child
semantics, allocation/progress, gap meaning, canonical manual/slot Review counts, production
states, timezone-aware factual dates, autonomy/publishing separation, bounded research,
provider scope/secrets, replay/restart, controls and roles. Existing F/E3/Visual Intelligence
regressions remain required.

`scripts/command_center_smoke.py`, invoked by repository browser smoke, uses a disposable
Workspace and real APIs on 1440px desktop and 390px mobile: empty/loading, single/group run,
total-count creation, double click/replay after reload, pause/resume, gaps, Review, production
wait, disabled autonomy, degraded provider, research, persistent API error/recovery, profile
switching, repeated refresh, diagnostics/draft retention, themes and overflow. Screenshots
are written under `artifacts/command-*`; existing main-nav/Character/Production/Library/
Calendar checks remain intact. Preview uses `scripts/codex_preview.sh` at port 8000 with
operator/background workers and external publishing disabled.

Real large-library indexing, LM Studio output quality, Comfy/GPU, E3 identity similarity,
Drive/human production, multi-profile workload calibration and downstream provider scheduling/
publishing E2E remain explicit local acceptance. None is proven by configured metadata or
mocked model/provider responses.

## Rolling Autonomy acceptance matrix (separate from Slice G implementation)

“AUTOMATED VERIFIED” refers to the tested contract, not real model/provider quality.

| # | Current milestone criterion | Classification | Evidence / remaining boundary |
|---|---|---|---|
| 1 | Multi-item intent without manual Library/Analyze/Post/Copy chain | AUTOMATED VERIFIED | Content Run 20-candidate integration; real API composer/replay; workstation model quality remains open |
| 2 | Omission of Review instruction never grants external writes | AUTOMATED VERIFIED | Content Run and Review safety regressions, provider transport blocked |
| 3 | Import automatically queues resumable indexing | AUTOMATED VERIFIED | Durable Asset Intelligence enqueue/recovery regressions |
| 4 | Large import resumes without restarting/batches of ten | REQUIRES REAL LOCAL ACCEPTANCE | Queue/restart tests pass; real 15,000+ Library/Drive load not accepted |
| 5 | Generated media receives provenance/metadata | AUTOMATED VERIFIED | Generation/identity receipt and metadata regressions; real GPU follow-up |
| 6 | Automatic QA before Copy/Review | REQUIRES REAL LOCAL ACCEPTANCE | Gating/receipt invalidation tested; real Vision/identity-fit quality unaccepted |
| 7 | Valid candidates arrive in Review automatically | REQUIRES REAL LOCAL ACCEPTANCE | 20-candidate automated path passes; real LM Studio/Comfy candidates still need operator acceptance |
| 8 | Rejection produces zero provider writes | AUTOMATED VERIFIED | Existing Review/Content Run regressions |
| 9 | Approved content continues through distribution scheduling | REQUIRES REAL LOCAL ACCEPTANCE | Internal scheduling/idempotency tested; real downstream provider E2E still required |
| 10 | Durable script/storyboard/brief lifecycle | AUTOMATED VERIFIED | ProductionArtifact lifecycle/lineage/restart regressions |
| 11 | Human media reconnects to artifact and Review | AUTOMATED VERIFIED | Asset attach → QA → Review integration and browser smoke; real shoot/Drive handoff remains follow-up |
| 12 | Permitted multi-profile calendar planning without state merging | REQUIRES REAL LOCAL ACCEPTANCE | Slice F relationship/isolation/allocation tests pass; real workload/capacity calibration open |
| 13 | Restart does not duplicate jobs/assets/candidates/Posts | AUTOMATED VERIFIED | Existing stage recovery/ambiguous-write/idempotency tests plus G read/replay restart |
| 14 | System/Command Center explains progress/blockers | AUTOMATED VERIFIED | Slice G projection + rendered desktop/mobile fixtures |
| 15 | Review remains normal human approval gate | AUTOMATED VERIFIED | No approval/publishing control in G; existing canonical Review safety tests |

This matrix does not declare Rolling Autonomy production-accepted. Future Voice/avatar/video,
large Performance Memory and media templates remain outside Slice G.

Local validation: **30 focused regressions, 402 full pytest, 15 unittest**, Python compile,
JavaScript syntax, repository check, browser UI smoke and Import/API smoke passed. Desktop/
mobile screenshots were captured and inspected, including the required port-8000 preview
and PL/EN labels. GitHub CI status is tracked separately in the implementation PR.

Slice G Command Center automated acceptance complete; Rolling Autonomy implementation slices A–G are present, while real workstation, model-quality, large-library, multi-profile workload and provider E2E acceptance remain explicitly tracked.
