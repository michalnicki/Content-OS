# Product Experience Recovery · First-use flow

Status: execution plan, 2026-11-06. This plan is about completing real user actions,
not introducing new showcase panels. Keep the Campaign Core architecture intact.

## Observable product goal

A user who has already connected a Facebook Page can, without visiting System:

1. choose the correct Content OS profile and see the selected Page;
2. open **Utwórz post**;
3. enter/edit copy, optionally select an image or generate one from Library;
4. preview the media and save the post to Review;
5. explicitly approve and publish it, or schedule it only if scheduler and
   profile publishing policy are enabled;
6. see the post in Review and, when scheduled, on the Calendar.

No external write may occur without a direct affirmative user action.
The Facebook Page selected in ProviderConnection, not an unrelated legacy
global token, is the intended destination.

## Slice 1: workflow now wired in this PR

- Primary global **Utwórz post** action, currently scoped to Facebook text and
  single-image posts.
- A simplified ComfyUI generation panel inside Library. Advanced sampler,
  seed, steps, workflow graph controls stay in System.
- Server-side manual generation cap: 1536 px per side, max 1.6MP, at most 2
  output images. These limits are checked on rendered workflow nodes.
- The selected profile persists across reloads; workspaces follow selection.
- Manually created Facebook posts appear in Review and can be approved and
  published there.
- Prototype/demo navigation is collapsed under 'Więcej · w budowie'.
- Cross-workspace publish endpoint enforces tenant context; manual publishing
  requires an APPROVED post.

## Important limitations (do not imply these are complete)

- Text copy is editable manually, but this flow does not yet provide brand-aware
  AI copy suggestions.
- Facebook photo publishing supports one Library image. No multi-photo
  albums, native video upload, tag/mention autocomplete, location, advanced
  link previews, or Facebook-native interaction features yet.
- The scheduling control is disabled unless Content OS's autopublish flag
  **and** profile publishing policy are enabled. End-to-end scheduling still
  requires an actual local Windows test; never enable for all profiles just
  because CI passes.
- Existing Page post history is not fully backfilled. The current ingestion
  reads up to 100 Page posts in one call, without cursor-based pagination.
  The Calendar is populated by Content OS posts/slots, not by all historic FB
  posts. Analytics use stored snapshots and currently default to 90 days.
- The Facebook Page picker lists resources from one Graph API response
  (limit 100), with search after six items. Multiple Page bindings within
  one Content OS profile are not yet supported.
- Existing profile connection setup must never require redoing Brand Kit.
  Test the entry point and fail safely on any unintended configuration overwrite.
- Existing Command Center, Creative Studio and Video Studio contain
  promotional/demo content. They must not look like fully functioning modules.

## Slice 2: Facebook read-model and history

- Enumerate available Pages with cursor pagination and search, retaining
  workspace/profile isolation; support >100 Pages and expose permission errors.
- Implement persistent cursor-based, resumable backfill of historical Page
  posts and per-post metrics within API availability/permission constraints.
  No fabricated historical metrics and no duplicates. Store source timestamps,
  Page IDs, metric types and last-sync status.
- Calendar: unify imported historical Page posts, scheduled Content OS
  posts and manual drafts without double-counting or cross-profile leakage.
- Analytics: visible filters for 7/30/90 days, 6 months, 1 year and
  maximum available history. Week/month/year aggregations only where data exists.

## Slice 3: complete post creation

- AI copy proposal/edit/preview based on profile Brand Brain, not fixed captions.
- More native Facebook post properties and formats, subject to supported Meta
  APIs and verified capabilities.
- Visible 'post published' confirmation with external Page post ID/URL and
  a safe reconciliation path for ambiguous requests.
- Onboarding mode for new accounts versus simple provider management for
  existing profiles. Brand values are never reset on reconnect.
- Role-based GPU budgets, usage counters and generation queue controls.

## Acceptance tests before calling any slice complete

1. Connect existing brand to FB with no Brand Kit changes.
2. Create FB text post and single-image post from empty Library via ComfyUI.
3. Manual preview, Review, explicit confirmation, single remote post ID.
4. Correct Page after profile switching; no legacy credentials or tenant leaks.
5. Scheduler OFF => cannot offer automatic scheduling.
6. Manual oversize/batch submissions are rejected on the server.
7. Real Windows E2E + UI smoke on 1440px desktop and ~390px mobile.
