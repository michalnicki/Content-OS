# Slice E — Production Artifacts v1

Implemented foundation: 2026-11-10. Active milestone: Rolling Autonomy / Content Orchestration.

A script requiring recording is production work, not a publishable Post.

`Intent → Content Run / ContentItem → ProductionArtifact → human production → linked final Asset → QA → Copy → existing Review → approval → existing scheduling`

## Canonical domain and persistence

Additive migration **11** creates `content_items`, `production_artifacts`, `artifact_assets`
and `artifact_events`. It does not replace, truncate or rewrite existing local content.

The repository previously had Campaign, ContentSession, EditorialSlot and Post, but no
ContentItem or PublicationVariant. The smallest new canonical parent is **ContentItem**:
Workspace/Profile, optional existing Campaign, originating ContentSession, stable item key
and title. ProductionArtifact is history underneath ContentItem, not a new campaign/project
hierarchy. PublicationVariant/Destination migration remains future work; existing
Post/PostDistribution remains the distribution implementation.

An artifact has workspace/profile, ContentItem, optional parent artifact, type/title,
structured payload and production spec, explicit status/blocker, revision, creator/origin,
timestamps and an optional unique EditorialSlot link. Asset links use a composite unique
key. Events preserve initial/generated content, edits, transitions, attachments and QA
handoff receipts. Deriving a child retains its parent's ContentItem and history.

Supported types:

- SCRIPT, STORYBOARD, SHOT_LIST, PHOTO_BRIEF, VIDEO_BRIEF, VOICEOVER, PRODUCTION_NOTES;
- RAW_MEDIA, EDITED_MEDIA, FINAL_MEDIA.

Type-specific data lives in JSON, not dozens of nullable type-specific columns. Textual
outputs use `payload.text`; optional `payload.shots` is a validated list of structured shot
specs: shot number, subject/action, start/end state, framing, camera motion, lighting,
duration, dialogue/VO, audio, identity, source mode and reference Asset IDs. Generated
STORYBOARD/SHOT_LIST outputs require shots.

## Explicit lifecycle

Normal path:

`DRAFT → READY_FOR_APPROVAL → APPROVED → TO_PRODUCE → IN_PRODUCTION → MEDIA_RECEIVED → EDITING → READY_FOR_REVIEW → QA_PENDING → REVIEW`

`IDEA → DRAFT` is also supported. TO_PRODUCE may go straight to MEDIA_RECEIVED;
MEDIA_RECEIVED may go straight to READY_FOR_REVIEW. Only FINAL_MEDIA may enter
READY_FOR_REVIEW, and an actual Asset link is required. Attaching a file never means QA
passed. READY_FOR_APPROVAL may return to DRAFT or be REJECTED. Production can enter BLOCKED
with an explanation; cancellation/recovery choices are explicit in the service transition
map and returned `allowed_transitions`. Impossible transitions fail with HTTP 409.

Production approval authorizes production only. It never creates a Post or provider write.
TO_PRODUCE/IN_PRODUCTION are normal durable human waits, not job failures. Earlier scripts,
briefs and media remain intact if a later stage fails. Parents do not automatically become
complete when one of potentially many children progresses.

Once a final artifact is handed off, its payload and media links are frozen. QA failure
persists BLOCKED and its cause. Derive a new final child for replacement/retry; the previous
QA/Review receipt remains auditable. Only cancellation is offered for a blocked handed-off
artifact. Production state stops at REVIEW: scheduling/publication truth belongs to the
linked EditorialSlot/Post/distribution lifecycle, exposed as `review_status`/`post_id`.
There is no independent Production Board publish action or forged PUBLISHED state.

## Content Run outputs

`POST /api/content-runs` retains SOCIAL_POST_CANDIDATE as its default and unchanged stage
path. It additionally accepts the seven textual artifact types above, optional campaign_id
and production_spec. Bounded count remains 1–20, one profile, existing horizon/request_key.

For example:

```json
{"target_profile_ids":["profile-id"],"brief":"Prepare 5 Reel scripts for next month","target_count":5,"horizon_days":30,"output_type":"SCRIPT","request_key":"reel-scripts-2026-12"}
```

The existing worker executes STRATEGY then ARTIFACT_PLAN. A configured local OpenAI-compatible
planner returns complete scripts/briefs, not placeholder templates. Each accepted output
commits its ContentItem/artifact/event atomically, keyed by run ID and item index. Malformed
or partial model responses use existing bounded retries; completed items survive, and only
missing indices are requested again. Missing models or incomplete outputs expose errors/gaps.
No media generation, EditorialSlots, ReviewOptions, Posts or provider writes are created by
this branch. Completion is WAITING_FOR_HUMAN, with artifact IDs/count and current stage.
Derived artifacts do not inflate the run's original output count.

## Operator API and Production Board

All routes below use existing tenant authentication and role checks. Foreign workspace
IDs return 404; Asset, Campaign, ContentItem, parent and reference ownership are checked.
Asset links/lineage remain within one profile. The list is deterministically ordered by
updated time and ID, scoped to the workspace (optionally profile), default limit 100/max 200.

- `GET/POST /api/production/artifacts`: list or create a stable-key artifact.
- `GET /api/production/artifacts/{id}`: detail, attached media and event history.
- `PATCH /api/production/artifacts/{id}`: revision-checked DRAFT/IDEA edit.
- `POST /api/production/artifacts/{id}/transition`: explicit status, revision, optional blocker.
- `POST /api/production/artifacts/{id}/assets/{asset_id}`: link an existing owned Asset.
- `POST /api/production/artifacts/{id}/review`: hand off FINAL_MEDIA; optional platform.

The existing Content view now provides Production Board, reachable from Review's
**Produkcja** button. It groups work by persisted lifecycle state and shows title/type,
profile, Campaign/Content Run origin, parent, media count, updated time, blocker and next
action. Details expose text/shots, draft editing, status actions, explicit Library attachment,
FINAL_MEDIA derivation and QA/Review handoff. The intake supports manual drafts or bounded
script/brief Content Runs. Existing jobs and Post table remain available below the board.
No drag/drop, new SPA, Command Center or unrelated navigation redesign is introduced.

The attachment dropdown uses the existing loaded profile Library assets; the API can
explicitly link any accessible Asset ID. Import/sync remains the existing Library/Drive
mechanism, followed by explicit linking. Linking preserves Asset provenance and is
idempotent; filename matching is never the canonical relationship. No new Drive subsystem
or export is implemented. Drive may store files; Content OS owns lifecycle and identity.

## Final media reconnection and Review

Derive FINAL_MEDIA from SCRIPT/VIDEO_BRIEF (or another production artifact), approve its
production step, attach final image/video Assets and explicitly mark READY_FOR_REVIEW.
The handoff transaction creates one existing ContentSession execution, EditorialSlot,
SlotAssets and dependency-keyed QUALITY → COPY → REVIEW PipelineJobs. It reuses supplied
media, never asks the operator to select it again, and does not run generation.

The dedicated execution session is worker history, not a new parent model; the ContentItem
retains the original run/campaign origin. Existing quality gates produce context-bound QA
receipts. Only verified media and successful Copy/Review preparation become existing
ReviewOptions/feed items. One video or compatible image selection is supported; Facebook
retains its current single-media boundary. QA failure blocks rather than faking success.

Only a later normal Review approval materializes a Post through Slice D. Publishing policy,
provider scheduling/reconciliation, disabled-publishing behavior and ambiguous Meta write
handling remain downstream and unchanged. Content Run completion, script approval,
attachment and final handoff never authorize unattended publishing.

## Identity / Avatar / Video boundary

**E2 follow-up:** `IDENTITY_CHARACTER_LIBRARY_V1.md` now implements canonical IdentityProfile
selection and frozen definition revisions. The declaration-only paragraph below records the
original Slice E boundary; legacy identity_ref data remains unresolved and is never treated
as authorization. Generation/voice/avatar/video execution remains unimplemented.

`production_spec` stores an **unresolved**, explicitly workspace-local identity reference,
production mode, renderer/version, voice reference, reference Assets and character-replacement
intent. These are declarative metadata, not resolved Identity entities, consent records,
permissions, licensed provider choices or execution authorization. Referenced Assets are
ownership checked. Structured shots can later feed a VideoPromptCompiler without coupling
to Wan, H3, LTX or a single Comfy workflow.

This preserves future SCRIPT → VOICEOVER → avatar output → FINAL_MEDIA and shot brief →
driving video → character replacement paths through derived artifacts. This PR does not
implement Identity Profiles, avatar/video generation, voice cloning, LoRA management,
provider-specific renderers, a VideoProject/NLE or dynamic Comfy routing. The approved fixed
Comfy STILL workflow and stateless generation contract are unchanged.

## Replay, restart and acceptance

Stable run/item/artifact keys, unique Asset links, revision claims and atomic handoff receipts
prevent duplicate outputs, media links, slots and Review handoffs. An edit replay with the
same accepted content and an identical transition are no-ops; stale different changes fail.
A restarted worker reuses committed outputs before requiring a model. Existing startup
recovery refreshes artifact QA state from durable slot/job receipts, including a crash after
QA/Review commit but before the artifact's receipt update. Later failures never delete
completed earlier artifacts. Post identity/replay remains the Slice D slot-to-Post link.

Focused regressions cover scripts/briefs, partial-output retry, additive migration, lineage,
state/revision validation, Asset ownership, API tenancy, restart checkpoints, QA failure,
existing QA/Copy/Review handoff and Review approval with publishing disabled. Existing
SOCIAL_POST_CANDIDATE and manual Review regression suites remain in the full checks.
Browser smoke exercises desktop/mobile production, attachment, handoff, reload, all primary
navigation, themes and console startup checks. Automated model/provider transports use mocks;
real local LM output quality, GPU/video QA, human production, Drive import and live providers
are separate acceptance boundaries.

Automated acceptance on this slice: 17 focused production regressions; full pytest **244
passed**; repository unittest **15 passed**; Python compile, JavaScript syntax,
`scripts/codex_check.sh`, Import/API smoke and desktop/mobile browser smoke passed.
The rendered Production Board was also inspected at port 8000 at 1440/390 px.
GitHub Actions results are recorded in the milestone PR; local checks alone are not a CI claim.

**Slice E Production Artifacts foundation automated acceptance complete; real production/Drive/avatar/video workflows remain follow-up acceptance.**

Rolling Autonomy as a whole remains active and incomplete. Real provider scheduling/publishing
acceptance remains governed by the existing downstream provider acceptance.
