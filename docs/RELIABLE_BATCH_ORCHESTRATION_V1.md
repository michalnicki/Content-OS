# Reliable Batch Orchestration v1 — Slice C

Implemented over ContentSession/PipelineJob and the existing worker. Review remains
the end of automation. No schema migration, queue service or publishing path was added.
The existing request bound (20 slots), workspace isolation and idempotency key remain.

## Audit and resulting contract

Previously QUALITY and COPY each ran every slot synchronously. A transient per-slot
exception could be hidden inside a DONE stage, while one media job in backoff blocked
unrelated media jobs. Collection exceptions could remain pending indefinitely.

For new runs the MEDIA coordinator now creates QUALITY and COPY PipelineJobs for each
slot, keyed `quality-slot-{id}` / `copy-slot-{id}`. Payload `depends_on` references the
existing media job key or slot Quality job key. This graph commits to the existing DB;
replaying MEDIA reuses job keys. Aggregate QUALITY/COPY jobs remain completion summaries.
Previously queued runs without these children retain their existing stage behavior.

Each worker execution handles one slot for QA/Copy. A pending media retry does not
block unrelated slots. Children wait only for their explicit predecessor; failed
predecessors yield explicit gaps without destroying successful work. Ready options
appear immediately through existing Review queries, before the entire run finishes.
Fixed Comfy prompt groups remain bounded and serialized while awaiting external work,
preserving the existing GPU handoff. A completed slot in a failed collection group
can still pass QA and Copy; unknown submissions are never resubmitted.

Safe processing errors retry at most three attempts, with exponential backoff starting
at 60 seconds, capped at one hour. ValueError/FileNotFoundError at job execution are
terminal. QA retains error retryability when wrapping per-asset failures; hard quality
rejects remain gaps, not retry loops. Copy errors are now failed/pending slot jobs,
not generic stage success. Failure of one slot preserves other Review candidates.

Comfy history/collection errors retry reads at most three times, retaining prompt
receipts and WAITING_EXTERNAL during backoff. After exhaustion the job fails visibly.
This never queues a replacement generation. A healthy remote render that is simply
not ready remains WAITING_EXTERNAL; no render timeout is invented by this slice.

## Persistence and progress

No second progress model is stored. GET /api/content-runs/{id} retains existing fields
and adds total_slots, completed_slots, processing_slots, waiting_slots, failed_slots,
partially_failed, automation_complete and per-slot states/errors. Error details include
attempts, max_attempts, retryable and not_before. Run status plus these counters distinguishes
waiting external work, partial failure with usable Review work, and completed automation.

Startup recovery reuses committed media, Quality option IDs and completed copy. Safe
RUNNING jobs return to PENDING, queued jobs stay queued, and known Comfy receipts resume
collection. Existing single-worker startup assumptions remain; distributed worker leases
are outside this slice. Pause/cancel retain the existing between-stage contract.

Library intelligence remains the subsystem from PR #125. Production is claimed before
opportunistic maintenance; no new indexing queue or mass re-analysis is introduced.
Media retrieval retains the existing bounded query (at most 1,000 candidate Asset rows,
80 ranked candidates) rather than loading an entire large Library. Generated intent
metadata cannot substitute for verified visual QA, even if an old numeric score exists.

## Verification and local acceptance

Automated tests use actual SQLite persistence and fixture images with controlled model
responses. They exercise 20-slot completion, failed-slot isolation, real retry backoff,
copy retry, terminal failure, reopened-DB recovery during QA/Copy and external collection,
request replay, stable Review identities and existing Review visibility. The production
transport is blocked in the fixture to catch accidental Meta access before Review.

Local workstation acceptance still requires a real large Library, LM Studio throughput
and copy quality, generated-media QA calibration, fixed Comfy GPU handoff/collection,
and restart during a real render. Real Meta publishing is not exercised by this slice.
No UI change or completion of the whole Rolling Autonomy milestone is claimed.
