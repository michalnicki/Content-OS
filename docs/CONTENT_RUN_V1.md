# Operator-triggered Content Run v1

Active Rolling Autonomy slices A/C. The larger milestone is **not complete**.

Current Slice F extension: `MULTI_PROFILE_ORCHESTRATION_V1.md` extends this single-profile
baseline to 1–10 permitted targets, retaining a 1–20 **total** count and existing profile-owned
execution. The single-profile architecture below remains compatible; the v1 multi-target
rejection described historically is superseded by Slice F.

## Contract and architecture

Content Run is `ContentSession(kind="content_run")`, not another orchestrator or
parent content hierarchy. `goal` holds the brief; `context_json` holds the validated
request (workspace, explicit single-element `target_profile_ids`, count, start date,
horizon, output type, approval boundary). Workspace ownership remains canonical
through Profile. Only `request_key` is a new nullable column; additive migration 8
adds a unique `(profile_id, request_key)` index and preserves legacy rows.

The request and eight initial PipelineJobs commit atomically. Existing job_queue,
job_runner and autonomy worker execute Strategy -> Session Planner -> Creative
Planner -> bounded Library indexing -> Media -> Quality -> Copy -> Review.
Strategy consumes existing research/performance evidence; this slice does not
force a new research/provider refresh on every request. The operator brief is
passed to Creative Planner and retained in each creative brief for downstream copy.

One request supports 1–20 candidates, a 1–90 day horizon (default 21), one profile,
and `SOCIAL_POST_CANDIDATE`. It respects daily capacity and existing dated work;
insufficient capacity/media/quality/copy is a gap, not a fabricated candidate.
Dates are suggestions in the profile audience timezone. Existing-media runs do
not reuse an asset across slots to inflate the count. Fixed Comfy profiles reuse
the approved bounded session generation path, with no graph or stateless-generation
changes. Generated QA must be available before a candidate can pass Quality.

Progress is computed from canonical jobs, slots, SlotAssets and ReviewOptions.
`review_ready` counts completed slots, not their alternative options. `review_ids`
contains completed option IDs; `artifact_ids` contains Asset IDs. QA creates internal
COPY_PENDING options; normal Review sees them only after final-media copy makes
them READY and the slot WAITING_FOR_HUMAN. No Post is created by a run.

## API

Tenant context is the existing authenticated/configured workspace context, not a
client-supplied workspace ID in the body. Existing `X-Workspace-ID` selection still
requires membership. Mutations require an existing mutating workspace role.

```http
POST /api/content-runs
Content-Type: application/json

{
  "target_profile_ids": ["profile-id"],
  "brief": "Prepare 20 food posts for the next three weeks",
  "target_count": 20,
  "horizon_days": 21,
  "output_type": "SOCIAL_POST_CANDIDATE",
  "request_key": "operator-request-unique-key"
}
```

Optional `start_date` is an ISO date. Multiple targets are rejected in v1; the list
contract leaves space for later explicit multi-profile orchestration.

- `GET /api/content-runs`: latest 100 runs in the active workspace.
- `GET /api/content-runs/{id}`: persisted status, stage, counters, IDs, gaps/errors.
- `POST /api/content-runs/{id}/pause`, `/resume`, `/cancel`: between-stage controls.
- Repeating create with the same key and body returns the existing run. A changed
  body with the same profile/key returns 409.

The existing worker starts by default even with rolling autonomy OFF, but in that
case consumes **operator Content Runs only**, without replenishment/intelligence
refresh/background indexing. `CONTENT_OS_PIPELINE_WORKER_ENABLED=false` disables
this worker for isolated tests or externally driven deployments. This is the same
worker loop and queue, not an additional scheduler. Publishing controls are unchanged.

## Approval, restart and cancellation guarantees

The run stage allowlist stops at REVIEW. No language in the brief grants publishing
permission. Autonomy and publishing remain separate. Enabling profile publishing
does not let a Content Run create a native Meta schedule or publish. Only an explicit
subsequent human approval enters the unchanged distribution lifecycle.

Stage jobs use unique session/job keys and compare-and-set claiming. Startup recovery
returns interrupted safe work to PENDING. Persisted plans, candidate IDs and completed
jobs are reused. Safe failures have bounded queue retries; one exhausted media item
or QA/copy gap does not prevent unrelated items reaching Review. Failed critical
planning stages block dependent work and expose ERROR. Resume continues paused work;
it does not silently reset exhausted failures or regenerate ambiguous work.

For interrupted Comfy submission, complete persisted batch receipts resume collection.
Missing/partial receipts become FAILED with an explicit reconciliation blocker and
MEDIA_GAP; they are never blindly resubmitted. WAITING_EXTERNAL collection resumes
after restart using existing prompt IDs. Collection errors do not resubmit generation.

Pause/cancel reject with 409 during a synchronous RUNNING stage; retry after that
stage finishes. Paused external work is collected after resume. Cancellation stops
pending/awaiting jobs locally and preserves assets, options and accepted Posts. It
does not kill an already submitted Comfy render or delete its files. Cancelled runs
cannot resume. Startup recovery assumes the existing single application/worker
process deployment; multi-process recovery leases are not implemented.

## Verification boundaries

Implemented: durable API/request, existing pipeline integration, approval boundary,
progress, bounded batch, additive migration, between-stage controls and safe restart.

Automated regression coverage uses actual SQLite persistence and fixture images,
real API/planning/media-ranking/QA/copy services and worker claiming, with controlled
local-model responses. It covers 20 Review-ready slots, no Posts/Meta transport,
request/job/candidate replay, reopened DB recovery, partial item failure, explicit
quality/copy/media gaps, workspace isolation, preserved manual/accepted work, and
ambiguous generation blocking. These tests do **not** establish local model quality.

No UI was added or changed. Local UI acceptance is not claimed for this API slice.
Real LM Studio/ComfyUI/Meta E2E is not verified by these tests.

Local acceptance still required:
1. Run the API request against a real profile/library with local models available.
2. Inspect topic diversity, brief fit, final-media copy, QA thresholds and resulting
   Review candidates; verify explicit gaps with insufficient material.
3. For the fixed Comfy profile, verify bounded prompt batches, VRAM handoff, receipt
   collection and generated QA, then restart while waiting for known prompt IDs.
4. Exercise pause/resume/cancel between stages; confirm persisted output identities.
5. Confirm no Post/provider object exists before explicit Review approval. Any later
   real Meta approval/distribution E2E remains a separate acceptance check.

## Coordination with Automatic Asset Intelligence

This change does not implement imported-asset auto-enqueue or generated metadata
ownership. It invokes existing indexing and QA. Shared edits are limited to:
ContentSession request key + migration 8; worker lifecycle/claim/recovery hooks;
main API/startup wiring; request-aware planner bounds; unused-asset filtering in
media selection; QA replay/required-media checks; profile-scoped copy context.
Kamil should reconcile migration numbering and these exact hooks when rebasing,
especially job_queue/job_runner, media_worker and quality_orchestrator. The remaining
active milestone slices (asset auto-indexing, Review feed, artifacts, multi-profile,
Command Center UI) remain separate work.

## Reliable batch extension

New runs now use per-slot QA/Copy PipelineJobs with explicit dependency keys, bounded
retry/backoff and additive per-slot progress fields. Aggregate stages remain summaries;
old queued runs retain compatibility. See `RELIABLE_BATCH_ORCHESTRATION_V1.md` for the
current retry, collection recovery and local acceptance contract.
