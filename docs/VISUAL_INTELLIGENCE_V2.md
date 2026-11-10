# Visual Intelligence v2 Foundation

Active milestone: Rolling Autonomy / Content Orchestration. This refines Slice B's existing
Asset Intelligence and supplies evidence to the existing Quality path. Base dev after PR #132:
`936120066b4690931b2bf9094a268525365dd371`.

`Asset → existing indexing / Quality → one Vision assessment → versioned evaluation → Library evidence → existing QA / Review`

## Actual-code audit and scope

The v1 `ai_quality` path already combined deterministic Pillow metrics and a local Vision
call. Its scalar overall score included 25% heuristic technical cleanliness. It persisted
only the latest tags/score, and existing indexing could skip already analyzed assets.
Generated-media QA, verified slot receipts, Production Artifact lineage and E2/E3 provenance
were already separate. Library had a detail pane, so no new UI subsystem is needed.

V2 adds structured evidence and immutable evaluation history around that infrastructure.
New image analysis through indexing, Quality and the existing quality API uses the same
Vision call for semantic metadata and visual execution. Technical-only legacy calls and
existing video representative-frame analysis remain compatible. It adds no second QA engine,
publishing gate, worker, model provider, crawler, embedding/RAG subsystem or workflow router.

## Evaluation domains

The structured result is canonical; a single `ai_score` is only compatibility/ranking data.

- **Semantic understanding:** visible subject, objects, environment/actions and apparent style.
  Profile/brief/provenance cannot be promoted into facts visible in the pixels.
- **Technical observations:** focus, exposure, clipping, grain/noise, color, geometry,
  compression and readability. These describe characteristics before judging defects.
  Measured Pillow metrics remain separately available in `measured_technical`; edge energy
  is a heuristic, not calibrated perceptual sharpness.
- **Artistic intent:** ACCIDENTAL, LIKELY_INTENTIONAL, STRONGLY_INTENTIONAL, UNCERTAIN or
  EXPLICIT, with confidence, evidence and VISUAL / BRIEF / STYLE_METADATA basis. Pixels
  cannot establish certainty: VISUAL confidence 1 / EXPLICIT claims are rejected. Brief and
  style attributions require corresponding context; attribution is still model evidence,
  not independently verified access to an author's thoughts.
- **Artistic execution:** whether an apparent choice works: e.g. dreamy softness can preserve
  hierarchy, while badly placed focus can obscure important eyes/product information.
- **Artistic coherence:** whether the choices work together. Grain, warm cast, direct flash,
  unusual crop and slight blur may form a coherent editorial/snapshot aesthetic.
- **Communication effectiveness:** hierarchy, visual attention, message, emotion, subject or
  product visibility and intended-use readability.
- **Contextual suitability:** SOCIAL_FEED, SOCIAL_COVER, STORY, REEL_COVER, AD_CREATIVE,
  EDITORIAL, LIFESTYLE, PRODUCT_HERO, PRODUCT_DETAIL and CAROUSEL_OPENER, each independently
  scored, with recommended/avoid uses and crop/framing notes.

Soft focus, shallow DOF, grain, noise, motion blur, flare, tilted horizons, blown highlights,
underexposure, unusual WB/crop, direct flash and analog effects are not automatic defects.
An image can have cleanliness 34, artistic execution 88, editorial suitability 94 and product
detail suitability 25. There is no sharpness threshold or cleanliness term in the v2 creative
compatibility calculation. Issues describe execution/communication problems, not a list of
all technical departures; observations do not automatically become Quality issue penalties.

## Versioned rubrics

Three internal v1 definitions are shipped:

| ID | Intended use | Execution / coherence / communication weights |
| --- | --- | --- |
| GENERAL_PHOTO | SOCIAL_FEED | .35 / .30 / .35 |
| SOCIAL_COVER | SOCIAL_COVER | .25 / .25 / .50 |
| AD_CREATIVE | AD_CREATIVE | .20 / .20 / .60 |

A definition includes rubric_id/version, media_scope, category, intended_use, criteria,
weights, hard-fail conditions, source_type/source_reference and active state. Migration 13
seeds these definitions; each evaluation references the exact stored version. Changing a
definition without increasing its version is rejected. Retired versions/history are preserved.
There is no user rubric editor or policy DSL. AD_CREATIVE evaluates visual suitability only;
it is not Ads execution, platform compliance or permission to submit an ad.

Compatibility score = .8 × rubric-weighted artistic execution/coherence/communication +
.2 × intended-use suitability. Technical cleanliness has weight zero. Valid explicit hard
failure evidence yields compatibility zero; the existing Quality qualification rules own
any downstream lifecycle decision. Legacy composition/aesthetic/publishability fields are
mapped from the richer result for existing consumers; "publishability" is not authorization.

Hard-fail codes are limited to unreadable/corrupt media, catastrophic visible artifacts and
explicit unmet requirements (required text/product/brief). Requirement failures must cite an
ID from linked production payload.requirements. Plain softness/grain/crop are not failure
codes. Unidentifiable image data gets a durable decoder-only UNREADABLE_MEDIA receipt, with
Pillow/version provenance and no model call; unavailable artistic scores are zero for use
ranking, with an explicit "not assessed" rationale. Missing files/transport/model failures
remain errors/retries, not fabricated creative judgements.

## Persistence, context and invalidation

Migration **13** is additive:

- `visual_rubrics`: immutable definition per ID/version/hash, active state and timestamp;
- `asset_visual_evaluations`: Workspace/Profile/Asset, Asset hash, rubric/version, evaluation
  version, model/version, fingerprint, frozen context/result, compatibility projection,
  provenance and timestamp. Unique Workspace/Asset/fingerprint prevents replay duplicates;
- nullable `assets.visual_rubric_id`: selected rubric for existing indexing, with no mass
  requeue or destructive changes to historical media/content/publication data.

A fingerprint includes evaluation-contract version, Asset ID/hash/path/source/media type,
Workspace, exact rubric definition, requested Vision model/version and endpoint hash,
Pillow version, Profile description/tone, generation provenance (including E3 identity,
adapter, reference hashes, prompts and workflow metadata), source metadata and explicit
same-profile ArtifactAsset production context. At most the eight most recent linked
artifacts supply their payload/frozen production spec; no caption/filename guessing or
cross-profile/workspace brief lookup is used.

Reference/media content identity follows the existing immutable Asset.content_hash contract.
Replacing media must change that identity; Drive thumbnail/read limitations remain v1's
boundary. A changed hash/rubric/model/context creates new evidence instead of overwriting an
old result. Input consistency is checked again before accepting the result. Old history stays
readable and is explicitly marked historical when it no longer matches current inputs.

`CONTENT_OS_VISION_MODEL_VERSION` is an operator-declared model/build version; omission is
stored as `unspecified`, never as a verified binary build. Bump it when changing weights
behind the same model alias. Neither a configured ID nor a successful fixture call proves
real-model quality or exact binary identity. Credentials are not persisted in evaluations.

Assets.tags retains existing quality_version/technical/vision fields plus a compact
visual_intelligence receipt pointer. Full structured records live in the evaluation table.
Asset.ai_score remains available to existing serialization, Library filters and ranking.
Immutable history is not a second provenance/lifecycle parent hierarchy. Explicit Library
Asset deletion removes that Asset's evaluations under the existing deletion contract.

## Jobs and API

Existing Asset index_status/attempts/backoff/restart recovery remain canonical. New image
indexing invokes the expanded Vision call once; cached identical evaluations avoid another
call, including restart after the evaluation commit but before Asset tags/receipt update.
Malformed v2 JSON retries within the existing three-attempt indexing budget. Production jobs
continue to take precedence over background maintenance; no new queue or competing worker.

Already analyzed v1 assets are not globally re-analyzed. An explicit v2 request upgrades an
individual Asset through the same queue. Profile batches remain bounded. Existing verified
v1 Quality receipts remain compatible. V2-backed slot receipts bind the current evaluation
inputs, so a changed v2 model/rubric/context cannot reuse the old slot receipt silently.

Workspace-scoped endpoints:

- `GET /api/visual-intelligence/rubrics`: the three shipped internal definitions;
- `GET /api/assets/{asset_id}/visual-evaluation`: selected rubric, current/latest evaluation,
  up to 20 historical results, index state/error and explicit video/identity boundaries;
- `POST /api/assets/{asset_id}/visual-evaluation?rubric_id=GENERAL_PHOTO`: enqueue through
  existing indexing or reuse current evidence. Mutating role required; unknown rubrics are
  rejected. Active analysis cannot be changed mid-flight. A local Vision model must be
  configured for new work. Repeated pending requests do not reset the retry budget;
- existing `GET /api/quality/{asset_id}` retains its original fields and adds the v2 detail.

Every Asset operation enforces Workspace ownership; rubric definitions themselves are
internal global definitions and contain no tenant evidence or credentials. Reads do not
trigger model calls.

## Library and Planner

The existing Library detail pane shows rationale, artistic execution/coherence/communication,
intent/confidence, expandable observations, strengths/issues, contextual scores, recommended
and avoid uses, crop notes, rubric/model version and current/historical state. A small rubric
selector/action queues an assessment and explains waiting/errors. Reopening the detail shows
the latest persisted result. Mobile uses the same pane; no new dashboard/navigation system.

Planner routing is unchanged. Existing scalar ranking compatibility remains, but v2's
per-use evidence is available for a later explicit relevance + suitability + viability hook.
This foundation does not claim that Planner already optimizes per-use suitability.

## Generated QA, Identity and future video

Generated-media QA remains distinct: anatomy, generation corruption and hard rejection run
through `generative_qa` and existing Quality/Review receipts. Attractive v2 art scores cannot
bypass a generated hard rejection. V2 creates no ReviewOption, Post, schedule or publishing
write. Review remains the human boundary, followed by existing policy-controlled distribution.

E3 identity provenance remains intact. Every v2 result declares **NOT_VALIDATED** for identity;
no face score/verifier or identity-similarity acceptance is inferred from aesthetics.

The result schema supports media_scope IMAGE/VIDEO, STILL_IMAGE/REPRESENTATIVE_FRAME/TEMPORAL,
per-observation temporal segments, open observation properties and per-use impacts. Future
handheld movement, autofocus, whip pans, exposure continuity, rolling shutter or edit-rhythm
observations fit that structure. The current v2 executor rejects temporal/video claims and
only evaluates still images. Existing video poster analysis remains explicitly representative
frame evidence; it is not upgraded into temporal validation by this PR. No audio analysis.

## Future hooks and acceptance boundaries

Rubric provenance can later describe EXPERT, COURSE, DOCUMENTATION, CASE_STUDY or PERFORMANCE_DATA.
No source ingestion, crawlers, courses, embeddings/RAG or Expert Packs are implemented.
Generator-neutral evaluation records may later support benchmark comparisons for the same
task/identity across renderers, including cost/latency evidence. No benchmark runner, model
search/downloader, workflow install or automatic renderer promotion is implemented.

Automated acceptance uses actual SQLite, decoding, queue/Quality/API persistence and controlled
Vision/QA responses. Browser fixtures test rendering of persisted evidence, not a real model's
art judgement. Real LM Studio output/schema reliability, representative Library calibration,
intentional-imperfection false positives, Drive thumbnail limits, latency/VRAM and large-library
throughput still require workstation acceptance. Identity similarity and temporal video remain
separate future capabilities. Rolling Autonomy is not complete.

Local automated acceptance: 31 focused v2 regressions; full pytest **332 passed**;
repository unittest **15 passed**; Python compile, JavaScript syntax, repository check,
browser UI smoke and Import/API smoke passed. Port-8000 rendered checks at 1440px and 390px
verified current-evidence reuse, rubric queue action, scrolling and no JS exceptions/overflow.
GitHub CI is tracked separately in the implementation PR.

**Visual Intelligence v2 foundation automated acceptance complete; expert-source ingestion, temporal video analysis, large-library calibration and real-model quality acceptance remain follow-up work.**
