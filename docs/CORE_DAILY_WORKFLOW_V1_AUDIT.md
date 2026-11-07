# Core Daily Workflow v1 — implementation audit and acceptance

Audit baseline: `dev` at `7c01197` (issue #75). This is a bounded Facebook daily-workflow slice, not a declaration that the entire milestone is production-ready.

## Actual code at baseline

| Path | Finding |
| --- | --- |
| `publication_service.py`, `models.py` | One mutable `PublicationAttempt` per post/platform. `Post.status` combined review, local scheduling and provider outcomes. A lost remote response was guarded, but a generic status update and manual retry could bypass that protection. |
| `meta_scheduling.py`, `meta_api.py` | Text and single-photo native scheduling already existed, including unpublished photo upload followed by `/feed` with `attached_media`. It was an extra action. Readback checked an individual object, not the Page scheduled-post listing. Remote IDs could be lost if creation succeeded but verification failed. The Graph version default was unversioned. |
| `account_config.py` | Each call selected the newest connection. An existing scheduled object had no durable connection/Page binding. |
| `calendar_service.py`, `main.py` | Generic edits and linked-slot moves could change only the local date. Cancel set `REJECTED`. Calendar inferred native scheduling from an `external_id` prefix; linked slots could hide the post's actual state. |
| `review_service.py` | Autonomous approval created local `SCHEDULED` directly, with no native handoff and no atomic claim against two concurrent approvals. |
| `prompt_agent.py`, `comfy_engine.py`, `first-use.js` | Autonomous Prompt Agent and stateless template rendering already existed. Normal manual generation bypassed the LM, accepted raw prompts and technical workflow inputs. |
| `app.js`, `visuals.js` | Review startup waited for analytics/research/Ads and subsequently integration/Comfy loading. Calendar drag used browser `prompt()`. |

## Implemented slice

### Durable state and migration

Migration 7 adds `Post.review_state`, `post_distributions`, and `publication_operations`. It preserves existing posts, IDs and legacy attempts; it does not rebuild or delete user content. Startup continues using the repository's metadata-create + numbered-migration sequence.

For Facebook, `review_state` is the content decision and `PostDistribution.state` is publication authority. `Post.status`, `publish_at` and `external_id` remain compatibility projections for existing consumers. This slice supports one Facebook destination per post/platform, with a pinned connection and concrete Page; account changes require a separate post. It does not implement multiple Facebook account variants on one Post.

Operations append STARTED, optional REMOTE_ID_RECEIVED, and terminal events under one operation key. Events contain request fingerprints, timestamps and remote identity without tokens. A compare-and-swap state/version claim is committed before external calls. A restart after an in-flight operation yields UNKNOWN. A returned creation ID is committed before readback. No automatic retry crosses an ambiguous Facebook write boundary.

Historical remote schedules are backfilled as UNKNOWN until readback. Historical attempts without a provable Page binding fail closed; they are never silently assigned to today's selected Page. Legacy `PublicationAttempt` remains unchanged for compatibility and for non-Facebook publishers. This is not a repo-wide migration of every provider to the new ledger.

### Native Meta lifecycle

- Approving a Facebook post with a date schedules it natively. The same applies to autonomous ReviewOptions. Missing publication permission/connection produces an actionable failure, not a claimed remote schedule.
- Scheduled single-image feed objects use `attached_media` with `published=false`, `scheduled_publish_time` and `unpublished_content_type=SCHEDULED`, after an unpublished photo upload. Text scheduling retains `message`, `published=false` and `scheduled_publish_time`. Regression tests assert the exact feed payload for both image sources (local file and URL) and for text.
- Version review for the upcoming live E2E: retain **`META_GRAPH_VERSION=v22.0`** as the explicit test baseline, matching `GRAPH_VERSION` and `.env.example`; no version upgrade is bundled with this payload correction. A nonempty environment override selects another explicit version, while unset/empty configuration falls back to `v22.0`. Record the effective version before testing and set `META_GRAPH_VERSION=v22.0` explicitly for this acceptance run. Mocked payload/configuration tests do not establish real Meta compatibility: **live verification of this version and the scheduled-image contract is still required**.
- Confirmation requires the exact remote ID in the fully paginated `/{page}/scheduled_posts` read model.
- Reschedule, publish-now and cancel use the pinned remote object and a credential snapshot for its connection/Page. A changed selected Page is rejected. A fresh read before mutation detects posts already published in Meta: cancel/reschedule stop without a write, and publish-now returns the observed published state. Meta can still change after that read; live-provider race behavior remains an E2E boundary.
- Reconciliation adopts provider-changed times and recognizes provider publication. It is available in the post drawer. The enabled scheduler also reconciles known remote schedules and never publishes local Facebook due dates as new objects.
- Cancellation retains the remote ID/history and the approved content decision. Generic content/status writes cannot rewrite a remote object's local mirror.
- Approval of an autonomous option atomically claims its slot and repeated approval reuses the existing post. Linked Calendar slots delegate to the same publication service.

Deletion precision: absence from the scheduled list, or Graph's ambiguous missing/inaccessible error, cannot prove deletion. It becomes UNKNOWN with a clear instruction to check Business Suite and access. A successful explicit DELETE receipt confirms CANCELLED. The implementation does not invent a deleted state from permission loss.

### Mandatory manual Prompt Agent

The normal `/comfy/generate` request is now `{user_brief, format}`. Raw positive/negative prompts, seeds, template selection and arbitrary inputs are rejected. This is an intentional API change; both bundled manual callers are migrated.

The existing Prompt Agent produces one validated item using the current Profile, tone and BrandKit, with fresh messages for every call. No LM configuration, network failure or malformed output can fall back to forwarding the brief. The server chooses the existing approved workflow and preset; the agent cannot change graph topology. The private fixed-workflow path remains separate. GPU/resolution limits are applied to the rendered graph as before.

The generation audit stores the original brief, final rendered prompts, model/version, context snapshot/sources, workflow, random seed and allowed settings. Existing stateless Comfy regression tests remain in force. This slice does not add campaign/post context selection to the manual brief UI.

### Operator surfaces

Review and Calendar expose the same post/distribution data, human-readable states, native sync, local planning, date picker, publish-now, cancellation, pre-handoff copy editing/rejection, duplicate-to-Review and archive actions. Editing local copy invalidates approval. Calendar drag opens the existing date/time drawer. Linked autonomous posts appear once with their actual publication state.

The ordinary generator exposes a visual brief and format. Technical inputs are not editable in that flow. Research/Ads/analytics and integration/Comfy calls are deferred until their views are opened.

## Verification boundaries

| Stage | Evidence / limit |
| --- | --- |
| Implemented | Code, additive migration and tests in this PR. |
| Automated checks run locally | `bash scripts/codex_check.sh` on an isolated SQLite database, targeted fake-Meta and Prompt Agent regressions, and `scripts/ui_smoke.py`. CI status must be checked on the PR's exact head; local checks are not CI. |
| Locally rendered UI verified | Browser preview from `scripts/codex_preview.sh`; 1440 px desktop and 390 px mobile. Main navigation, theme switching, no duplicate navigation/startup JS errors; create/edit/local-plan/duplicate/archive and the brief-only generator inspected. Screenshots captured. This is the sandbox preview, not the production Windows installation. |
| Real Meta E2E | **Not performed.** No real Page write, OAuth/token lifecycle, Business Suite visibility, timing tolerance or native photo contract is claimed verified by mocked tests. |
| Local LM/GPU E2E | **Not performed.** Tests validate the boundary with fake LM/Comfy responses; the actual local model/workflow/RTX stack still needs the checks below. |

## Remaining milestone work

- Run the real culinary Page and local LM/Comfy acceptance scenario below.
- Discover/import schedules created wholly outside Content OS. Current reconciliation follows already known remote IDs, not all external posts as new local content.
- Add evidence-backed recovery for an ambiguous creation with no returned remote ID and for old attempts without Page identity. Such cases stay blocked rather than guessing or offering a blind retry.
- Distinguish externally deleted objects from revoked visibility only when provider evidence permits it. Automatic deletion confirmation is intentionally conservative.
- Broaden periodic reconciliation independently of the legacy autopublish loop; this slice supplies explicit sync even when autopublish is off.
- Remote copy/media replacement is not supported. After cancellation, the retained post remains historical; duplicate it into Review for a changed publication. Pre-handoff media replacement and a fully merged Review card presentation remain follow-up work.
- Generalize the new distribution ledger to multi-destination/non-Facebook publication. No Ads, Video Studio or Creative Studio expansion is included.

## Manual live acceptance — culinary Facebook Page

Record app commit, Graph version, profile, connection ID, Page ID, post/distribution IDs, remote IDs and screenshots. Never include access tokens. Keep autonomy/autopublish off unless explicitly testing those paths. Use the existing conservative scheduling window: 20 minutes–29 days, in the profile's audience timezone.

1. **Text now:** create a text post, approve, publish now. Verify exactly one Page object and the same ID in Content OS; refresh and confirm PUBLISHED.
2. **Image brief:** generate from “Carbonara on a wooden table, natural warm restaurant evening light, no text.” Check LM -> fixed preset -> Comfy -> Library -> Review. Inspect stored brief/final prompts/model/workflow/seed. Stop the LM and verify a new brief fails without a Comfy job. Generate a distinct second brief after restarting the LM and check isolation.
3. **Image now:** use the generated asset, approve, publish now. Verify the Page photo/feed object and local remote identity, with no duplicate.
4. **Text schedule:** approve a future text post. Verify REMOTE_SCHEDULED only after readback, and find that ID/time in Business Suite Planner.
5. **Image schedule:** repeat with one image. Verify the scheduled feed object references the intended photo and is visible in Planner.
6. **Change in Content OS:** change the text post's date/time. Compare IDs before and after; confirm the same object has the new time in Meta.
7. **Change in Meta:** change its time in Business Suite. Use “Synchronizuj z Meta”; confirm Calendar adopts the remote time. Changing the selected connection's Page must not retarget the existing object.
8. **Publish scheduled now:** publish one scheduled item now. Confirm the same remote ID is published, removed from the schedule, and not duplicated.
9. **Cancel:** remove another scheduled item. Confirm the original object disappears from Planner, distribution is CANCELLED and content remains APPROVED. Separately delete a test item in Meta: sync must report uncertainty rather than a false confirmed cancellation when provider evidence is ambiguous.
10. **Restart:** restart Content OS without replacing its database. Verify bindings, IDs, intended/confirmed times and operation history persist. Simulate an interrupted/ambiguous test write only in a controlled environment; verify UNKNOWN blocks repeat publication and generic status edits.

Do not mark issue #75 complete or enable unattended publishing solely because CI passes.
