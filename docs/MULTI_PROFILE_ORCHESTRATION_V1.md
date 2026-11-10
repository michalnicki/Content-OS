# Slice F — Multi-Profile Orchestration v1

Active milestone: Rolling Autonomy / Content Orchestration. Base dev after PR #133:
`10794a45a001962f568e7466219fad2e08a7a86d`.

`one operator intent → persisted allocation → existing profile-owned ContentSessions / PipelineJobs → QA / Copy or Artifacts → profile-specific Review → existing approval / distribution`

## Audit and architecture decision

The actual runner, Strategy, media jobs, Comfy receipts, Quality, Copy and artifact generation
consistently assume one owning Profile per ContentSession. Sharing one executable session
between profiles would require changing those ownership and stage-dependency invariants.

Slice F therefore adds **grouping fields on ContentSession**, not another orchestrator:

- single-profile Content Runs retain kind `content_run` and the same stage graph;
- multiple targets get one `content_run_group` ContentSession containing the operator request,
  frozen allocation/evidence and no executable jobs;
- each nonzero allocation gets one child `content_run` with parent_session_id, one explicit
  profile_id and the existing eight stages (or Strategy/Artifact Plan for textual outputs);
- the same job queue/worker executes those children. Group status is a projection of child
  session state, refreshed by the existing worker/recovery and derived for API reads;
- the group's anchor profile_id is a technical ownership link to the Workspace, not a shared
  account/brand or an execution profile. No Strategy/media/QA job runs on the group itself.

No new job runner, queue, scheduling service, Campaign hierarchy or publication model exists.
A profile's planning/copy failure blocks its own dependents while other profile work continues.
A critical failed child exposes its blocked pending jobs; it does not pretend they will retry.

## Additive migration 14

- `profile_relationships`: Workspace, unique directed source/target pair, enabled flag,
  separate calendar-context permission, overlap, reuse modes, allowed/blocked topics,
  native-collaboration permission, notes, revision and timestamps;
- nullable ContentSession.request_workspace_id and parent_session_id;
- unique `(request_workspace_id, request_key)` for new public requests and unique
  `(parent_session_id, profile_id)` for child execution.

No existing row/key is rewritten or deleted. Legacy per-profile keys remain nullable in the
new Workspace identity column. Replay lookup also inspects legacy root requests in the
Workspace; an ambiguous historical key returns a conflict requiring a fresh key rather than
arbitrarily choosing one old run. Existing Posts, slots, options, Assets, Identity, evaluations
and production history are preserved.

## Request and count semantics

The existing POST /api/content-runs body remains valid. It now accepts 1–10 unique active
same-Workspace targets. Duplicates/whitespace are normalized and IDs sorted before identity
comparison. Count remains **1–20 total outputs**, never per-profile multiplication.

```json
{
  "target_profile_ids": ["profile-a", "profile-b", "profile-c"],
  "brief": "Prepare six apartment content candidates",
  "target_count": 6,
  "horizon_days": 21,
  "request_key": "apartments-three-profiles-2026-11"
}
```

The API checks every target and role before committing execution. Count allocation is a
bounded deterministic fair distribution over available calendar capacity, ordered by free
capacity then stable ID. Capacity uses existing dated work and the profile's daily cap.
Targets may get zero allocation; they remain in the breakdown but do not get fake jobs.
Calendar overload leaves an explicit unallocated count. Single-profile semantics retain
the full requested quota and expose the existing planner gaps when capacity is insufficient.
Text artifacts divide the total without pretending they already occupy publication slots.

Allocation, per-profile start dates, capacity snapshot and evidence commit with all children
and initial jobs in one transaction. Replay/restart does not recalculate allocation or dates.
Same Workspace/key plus a normalized identical request returns the original group/run;
changed targets/count/brief/horizon/output/spec returns conflict. A different first/anchor
profile cannot evade this identity. Same key is isolated between Workspaces.

Campaign-scoped requests still require one owning Profile. This slice does not invent
multi-profile Campaign ownership. Explicit/default production Identity binding is validated
and frozen separately for each artifact child; no identity defaults or availability are shared.

## Directional relationship permissions

No edge exists by default. Creating an edge also defaults enabled=false, overlap=NONE,
calendar_context_enabled=false, no reuse modes and no native-collaboration permission.

For a configured `A → B` edge:

- calendar_context_enabled lets **A's planner inspect B's bounded calendar**;
- reuse_modes permits **A-owned source work to be recommended for B**;
- these are separately configured permissions; neither grants the reciprocal edge;
- allowed/blocked topics constrain source reuse, not account credentials or publishing policy;
- overlap NONE blocks reuse even if enabled. SAME_ASSET_SAME_MESSAGE also requires STRONG
  overlap and matching description/tone/language and semantic BrandKit context. Different
  audiences/brands may still receive SAME_ASSET_VARIANT_COPY recommendations;
- source/request-topic and target-context fit use conservative inspectable token overlap;
  explicit allowed topics provide an operator-configured fit boundary. This is not learned
  audience/performance optimization.

Self/foreign/nonexistent relationships and unknown modes are rejected. PATCH uses revision
compare-and-set and only changes supplied fields. AuditEvent records actor/config history.
Disabling or revising an edge prevents future recommendations/calendar consumption. Historical
run snapshots and audit remain; returned historical opportunities mark eligible_now=false
when their original permission revision is no longer active. Eligibility indicates permission
currency, not validated quality/rights or execution support.

## Calendar coordination inside the existing Planner

A bounded read projection covers local Post/EditorialSlot occupancy, dates, topic, format,
review state and safe distribution-state/intended-date summaries. Archived/rejected Posts
are excluded; linked slots are not double counted. It never loads sibling analytics,
ProviderConnections, account IDs, remote IDs, tokens or Brand Brain into planning evidence.

Profile schedules use existing naive audience-local storage conventions. Comparisons convert
with the owning Profile's timezone; no assumption that all calendars use operator time.
Target capacity reads up to 500 items; overflow is conservatively reported as unavailable
capacity. Related context reads up to 100 items per relationship and surfaces truncation.
At most 100 relevant active relationship edges participate in a request; unrelated Workspace
edges are not loaded into the request.

Existing Session Planner generates strategy-based suggestions. Its new bounded constraint
pass reads only explicitly permitted calendars and rechecks permission revisions. Children
without outgoing calendar dependencies plan first; a coordinating child can then consider
their committed new work. For initial, unapproved suggestions it detects:

- own/related items within one hour;
- strongly overlapping topic labels within 24 hours (a conservative topic-overlap warning,
  not proof that two images/captions are duplicates).

It searches within the original horizon, keeps daily caps, and proposes another free time
where possible. Existing approved/scheduled work is never moved/deleted. Failure to find a
compatible suggestion becomes COORDINATION_GAP, with explicit evidence rather than fabricated
coverage. Adjustments/warnings are persisted in the child's plan. Permission changes retain
historical evidence but block future consumption. These defaults need real workload tuning.

This is an initial-plan constraint pass, not a second scheduler. Human approval and the
existing internal/provider scheduling lifecycle remain unchanged; later changes/new remote
work are not globally locked or continuously optimized by this foundation.

## Reuse recommendations and workload

The snapshot checks permitted source inventory **before** profile execution. Source scans
are bounded to 100 indexed/high-scoring media Assets and 20 approved/in-production/Review
artifacts per edge, with at most 60 recommendations per run. Format/topic mismatches and
blocked topics are excluded. Text artifacts can support derivative-production recommendations;
they are never presented as directly publishable media.

Modes remain distinct:

| Mode | Current behavior |
| --- | --- |
| NATIVE_COLLAB | PLANNING_ONLY / CAPABILITY_NOT_IMPLEMENTED, only with explicit permission |
| SAME_ASSET_SAME_MESSAGE | Planning only, explicit strong compatible messaging required |
| SAME_ASSET_VARIANT_COPY | Planning only, target-specific hook/copy/CTA/QA required |
| DERIVATIVE_EDIT | Planning only, future derivative production dependency |
| SEPARATE_PRODUCTION | Existing owning-profile pipeline; no foreign media attachment |

Each opportunity retains source/target, relationship revision/config snapshot, source ID/hash
or artifact revision/ContentItem link, mode, rationale, target BrandKit summary and incremental
production implication. **None is executable cross-profile materialization in v1.** Asset,
SlotAsset, QA and Review ownership checks are unchanged. A target with no owned media gets
MEDIA_GAP rather than having a source profile's Asset silently attached.

Workload exposes allocated count, bounded own-library coverage, minimum new production,
potential reuse, potential avoided work, executable cross-profile reuse=0 and actual avoided
new production=0. Counts are inspectable estimates: own-media output coverage is an upper
bound before QA/multi-asset format requirements, so actual production may be higher. No
invented hours, budget savings or production completion are reported. Calendar feasibility
is distinct from unverified media/QA feasibility. Recommendations do not silently reduce the
requested count or commission work outside existing profile production policy.

## Profile isolation and Review

Each child's Strategy uses its own profile ID and evidence. Creative Planner, Copy and artifact
requests receive the target's own BrandKit/category/tagline/voice and profile/language context.
The coordinating request never pools analytics, provider policy, Research state, identities
or accounts. Source captions/Brand Brain are not silently copied to target models.

Review stays profile-specific. A decision on A cannot approve/reject B. No Post or external
provider schedule/publish write occurs merely because a group completed. Subsequent human
approval uses the existing distribution policy; no native collaboration or provider feature
is added. E3 stateless/fixed-Comfy submission and ambiguous-receipt safeguards are unchanged.

## APIs and Slice G consumption

- GET/POST `/api/profile-relationships`;
- GET/PATCH `/api/profile-relationships/{id}` (revision required for PATCH; audit history on detail);
- existing POST `/api/content-runs`, normalized single/multi-target contract;
- existing GET `/api/content-runs` lists top-level requests, not every internal child;
- existing GET `/api/content-runs/{id}` includes allocation, aggregate counts, per-profile
  child progress/IDs/gaps/errors/workload, calendar warnings, reuse opportunities/decisions,
  feasibility and blockers;
- existing pause/resume/cancel actions apply atomically to all children for a group.

Reads are Workspace scoped. Mutations require existing mutating roles; viewers cannot
configure relationships/create/control runs. A running synchronous child stage prevents
partial group control; claim checks the parent's paused/cancelled state atomically.
Cancellation retains completed outputs/history and existing Comfy reconciliation boundaries.
Known child work and job keys survive startup recovery without duplicate slots/options/assets.

Slice G can consume this real API state later. No Command Center, navigation, relationship
management UI or unrelated surface is implemented here. Existing single-profile UI/API
clients remain compatible.

## Verification and remaining acceptance

Automated fixtures exercise one Workspace, three distinct apartment profiles, A→B/C edges,
existing scheduled work, selective media/topic fit, different messaging, disabled permissions,
capacity gaps, retries, restart, group controls and rejection isolation. Provider transport
is blocked; model responses are controlled. These tests do not establish real multi-profile
throughput, editorial quality or production savings.

Follow-up: real calendars/libraries/model workloads and tuning of capacity/topic spacing;
safe cross-profile production materialization with rights and renewed target QA; native
provider collaboration only after proven capability; Slice G UI and later Marketing OS work.
No Campaign Core/PublicationVariant expansion, new Comfy workflow, Ads, video/voice, Expert
Knowledge, merged analytics or unattended publishing is claimed. Rolling Autonomy remains
incomplete.

Local automated validation: **40 focused Slice F regressions**, **372 full pytest**, **15
repository unittest**, Python compile, JavaScript syntax, repository check, existing browser
UI smoke and Import/API smoke passed. No product UI changed. GitHub CI is tracked separately
in the implementation PR. Controlled models/provider blocking do not establish real model,
workstation or provider-native acceptance.

**Slice F multi-profile orchestration automated acceptance complete; real multi-profile workload calibration, production-reuse materialization and provider-native collaboration remain follow-up acceptance work.**
