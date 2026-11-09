# Automatic Asset Intelligence v1

Updated: 2026-11-09
Status: Rolling Autonomy / Content Orchestration — Slice B implementation

## Purpose

Imported Library media should become searchable and usable by the autonomous pipeline without requiring the operator to click repeated manual analysis batches.

Canonical path:

Import -> Asset PENDING -> background Vision / metadata / fingerprint / embedding -> DONE

The same Content OS worker that already runs pipeline maintenance performs indexing. There is no second orchestration engine or separate queue service.

## Durable Asset state

Each image/video Asset now persists:

- index_status: PENDING / INDEXING / RETRY / DONE / ERROR
- index_attempts
- index_error
- index_not_before
- indexed_at

New imported Assets enter PENDING automatically.

An application restart converts interrupted INDEXING items to RETRY. Safe failures use bounded retry with backoff. After the retry budget is exhausted, the individual Asset becomes ERROR without stopping the rest of the Library.

Already analyzed unchanged Assets are marked DONE and are not reprocessed.

## Background execution

Automatic Library indexing is independent from profile Rolling Autonomy.

With CONTENT_OS_BACKGROUND_INDEX_ENABLED=true and a configured Vision model, the existing pipeline worker processes pending Assets when no higher-priority pipeline work is claimed.

This means autonomy may remain OFF while Library ingest continues to become searchable.

## Progress

GET /api/library/{profile_id}/intelligence returns:

- total
- done
- pending
- indexing
- failed
- remaining
- percent

Library shows analyzed / total progress and failed count.

POST /api/library/{profile_id}/intelligence/retry requeues failed Assets. Manual selected analysis remains available as an explicit re-analysis path, not the normal ingest workflow.

## Generated media

ComfyUI outputs receive baseline generation provenance and semantic metadata when they are registered:

- source
- prompt/session/job/slot context where available
- intended subject/theme
- intended format/objective tags

This metadata is useful immediately, but it does not replace verification. Generated media still passes the normal QA / brief-fit gate before downstream Copy and Review.

## Boundaries

This slice does not:

- add a separate queue service;
- add a new Vision provider;
- redesign the fixed ComfyUI workflow;
- auto-approve content;
- expand Command Center;
- implement Video Studio or Ads work.

## Remaining local acceptance

Cloud/CI can verify state transitions, retries, restart recovery, API progress and UI wiring.

Local workstation acceptance still needs a real large import with the configured Vision model to confirm throughput, GPU scheduling and long-running progress behavior on the production environment.
