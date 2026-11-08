# Core Daily Workflow v1 — live test checklist

Updated: 2026-11-08
Status: manual acceptance checklist for issue #75.

Use the culinary Facebook test profile.
Keep autonomy OFF and unattended publishing OFF unless a test explicitly needs otherwise.
Do not include access tokens in screenshots or notes.

## Before testing

- Update local Windows checkout from `dev`.
- Restart Content OS.
- Confirm the selected culinary profile.
- Confirm the intended Facebook Page is connected.
- Confirm `META_GRAPH_VERSION=v22.0` for this acceptance run.
- Start LM Studio / local planner model.
- Start ComfyUI.
- Keep Meta Business Suite Planner open in a second window.

Record:
- app commit SHA;
- profile;
- connection ID / selected Page;
- tested post IDs;
- remote Meta IDs;
- screenshots of failures.

## 1. Text -> publish now

1. Create a text-only post.
2. Save to Review.
3. Approve / publish now.
4. Check Facebook Page.

PASS:
- exactly one real Page post;
- Content OS shows PUBLISHED;
- remote ID is present;
- refresh/reload keeps the same state;
- no duplicate appears.

## 2. Image generation from normal brief

Use a fresh brief, e.g.:
`Carbonara on a wooden table, natural warm restaurant evening light, no text.`

PASS:
- everyday UI asks for brief + format, not raw Comfy prompt controls;
- local LM Prompt Agent runs before Comfy;
- Comfy job is created only after Prompt Agent succeeds;
- result reaches Library;
- audit/debug data contains user brief, final prompts, model, workflow/preset and seed;
- stopping LM causes a new generation to fail clearly rather than forwarding raw brief to Comfy;
- after restarting LM, a second unrelated brief does not inherit the first prompt.

## 3. Library -> post with image

1. Open any Library image manually, including one rejected by AI Quality if available.
2. Choose create/use in post.

PASS:
- composer opens;
- manual asset selection is not blocked by AI rejection or missing AI analysis;
- selected image is attached;
- creating/saving the post does not throw the user into Settings.

## 4. Image post with empty copy

1. Create a post with one image.
2. Leave caption empty.
3. Save to Review or publish as allowed.

PASS:
- image post can exist with no caption;
- text-only post still requires text where appropriate;
- no unexpected redirect to Settings.

## 5. Image-aware AI Copy

1. Select an image in composer.
2. Use AI Copy.

PASS:
- copy reflects visible content of the selected image;
- Vision/AI analysis is generated when needed;
- wrong/stale image context from another asset is not used;
- a clear error appears if configured vision model is unavailable.

## 6. Review: additional copy variant

1. Open a Review creative.
2. Note the first caption.
3. Click `Inne copy`.

PASS:
- original caption remains;
- a second copy variant is added for the same media;
- variants are meaningfully different;
- both remain editable;
- approving one creates one Post, not duplicates.

## 7. Text schedule -> Meta Planner

1. Create/approve a future text post.
2. Schedule it at least 20 minutes ahead.

PASS:
- Content OS reports REMOTE_SCHEDULED only after provider confirmation;
- same object is visible in Meta Business Suite Planner;
- time matches;
- remote ID is stored.

## 8. Image schedule -> Meta Planner

Repeat #7 with one image.

PASS:
- one scheduled feed object appears in Planner;
- intended image is attached;
- Content OS and Meta show the same time;
- no duplicate photo/feed publication appears.

## 9. Scheduling UX

PASS:
- clicking Schedule with no date/time focuses/opens date-time selection;
- after setting a future schedule, immediate Publish now does not compete as the primary action;
- clearing schedule restores immediate-publish behavior where applicable.

## 10. Create from empty Calendar day

1. Click an empty day in Calendar.

PASS:
- composer opens;
- clicked date is already prefilled;
- post can be completed without manually reopening Calendar/System.

## 11. Content OS -> Meta reschedule

1. Take a REMOTE_SCHEDULED post.
2. Change its time in Content OS.

PASS:
- same remote Meta object ID remains;
- Planner shows the new time;
- no second scheduled object is created.

## 12. Meta -> Content OS automatic reconciliation

1. Change the same post time directly in Meta Business Suite.
2. Do not use any manual sync button.
3. Wait for background reconciliation or refocus/reopen Calendar.

PASS:
- Content OS adopts the Meta time automatically;
- no `Synchronizuj z Meta` button is required in normal UI;
- same remote ID remains.

## 13. External Meta schedule discovery

1. Create a new scheduled Page post directly in Meta Business Suite.
2. Do not create it first in Content OS.

PASS:
- Content OS discovers it automatically;
- exactly one local mirror appears;
- local mirror has same remote ID/time;
- another reconciliation does not create a duplicate;
- discovery itself performs no provider write.

## 14. Publish scheduled post now

1. Choose a REMOTE_SCHEDULED post.
2. Use Publish now.

PASS:
- same remote ID is published;
- scheduled object disappears from Planner;
- one published object exists;
- Content OS moves it to actual publication time;
- abandoned future Calendar card disappears.

## 15. Cancel scheduled post

1. Choose another REMOTE_SCHEDULED post.
2. Cancel/unschedule it.

PASS:
- object disappears from Planner;
- distribution becomes CANCELLED;
- content decision remains APPROVED, not REJECTED;
- post no longer occupies future Calendar date;
- media/copy history remains.

## 16. Provider-side deletion / lost visibility

1. Delete a test scheduled object directly in Meta or simulate inaccessible visibility.

PASS:
- Content OS does not invent CANCELLED solely because object is absent from scheduled list;
- uncertain cases become UNKNOWN / actionable error;
- no blind resend occurs.

## 17. Profile / Page switch safety

1. Schedule a post on Page A.
2. Change selected Page/connection for the Content OS profile.
3. Try to mutate the old scheduled object.

PASS:
- Content OS does not silently redirect the existing post to Page B;
- operation is blocked or requires restoring the original Page binding.

## 18. Restart persistence

1. Leave at least one known scheduled object.
2. Restart Content OS without replacing DB.

PASS:
- post/distribution state survives;
- remote IDs survive;
- intended/confirmed times survive;
- Calendar matches provider after reconciliation;
- no duplicate write is triggered after restart.

## 19. Controlled ambiguous-create recovery

Run only in fake/test environment, not by intentionally creating uncertain real Meta writes.

PASS:
- lost create response with exactly one matching scheduled provider object recovers that remote ID;
- zero matches => UNKNOWN;
- multiple matches => UNKNOWN;
- no second provider write is attempted.

## 20. Calendar basic actions

For a local/approved item where applicable verify:
- view;
- edit copy;
- set/change date;
- publish now;
- cancel/unschedule;
- duplicate to Review;
- archive/delete where allowed;
- provider state/error visible.

Known remaining Core Daily Workflow work:
- pre-handoff replace-media UX;
- final convergence of manual Post and autonomous ReviewOption presentation.

## Acceptance result

Do not close issue #75 solely because automated CI is green.

Close the milestone only after:
- required live Meta tests above pass;
- local LM/Comfy tests pass;
- failures discovered here are fixed or explicitly removed from milestone scope by user decision.
