# Content OS — local validation runbook

Target: first real autonomous 30-day calendar with ready-to-review posts.

## 1. Update and boot

1. Run `update_windows.bat`.
2. Review `.env` against the current `.env.example`.
3. Run `start_windows.bat`.
4. Open Content OS and check **Integracje -> Gotowość systemu**.

Do not enable autopublishing yet.

## 2. Required local runtime

### Planner / Copy
Run an OpenAI-compatible local server (LM Studio or compatible) and configure:
- `CONTENT_OS_PLANNER_BASE_URL`
- `CONTENT_OS_PLANNER_MODEL`

### Vision QA
Configure a vision-capable model:
- `CONTENT_OS_VISION_BASE_URL`
- `CONTENT_OS_VISION_MODEL`

### Semantic media search
Configure an embedding model:
- `CONTENT_OS_EMBEDDING_BASE_URL`
- `CONTENT_OS_EMBEDDING_MODEL`

Embedding search is optional for boot, but strongly recommended before judging media matching quality.

### Video / Reels
FFmpeg and ffprobe must be available through PATH or:
- `FFMPEG_BIN`
- `FFPROBE_BIN`

## 3. Media

For Michał profile:
- attach local archive/folder and scan, and/or
- import the relevant Google Drive folder.

Drive import indexes metadata. AI QA uses Drive thumbnails where possible; it does not mass-download masters. Originals are materialized only when needed for final publishing.

Check:
`GET /api/bootstrap/michal`

Expected:
- media.total > 0
- planner ready
- vision ready
- blockers empty or only optional capabilities

## 4. Calibration before autonomy

Do not immediately index tens of thousands of files.

First:
1. Run AI Quality on 20-30 deliberately mixed photos.
2. Include excellent, average, blurry, under/overexposed and irrelevant frames.
3. Inspect Vision descriptions/tags and QA ranking.
4. Search for known archive concepts:
   - wedding
   - automotive
   - landscape
   - portrait
   - Polish flag / red-white motif if such media exists
5. Verify that near-duplicate frames are suppressed.
6. Verify one local video/Reel poster and QA if Reels are enabled for the profile.

Tune thresholds/model choice before large background indexing if the output is poor.

## 5. First autonomous Michał cycle

Profile policy should normally be:
- autonomy: enabled
- analytics: enabled
- publishing: disabled
- generation: existing_media
- allowed formats: photo / carousel / reel when video QA is verified
- daily safety cap: 3

Enable global autonomy only after planner + Vision are working:
`CONTENT_OS_AUTONOMY_ENABLED=true`

Restart Content OS.

The worker should:
1. refresh available account performance,
2. classify historical posts into stable themes,
3. collect events/trends/news/community signals,
4. synthesize source-backed editorial opportunities,
5. calculate theme/format/time/frequency strategy,
6. create the next calendar,
7. index enough media to execute it,
8. select media,
9. run Quality,
10. write copy,
11. stop at Review.

Success:
- Calendar shows real future slots.
- Review contains complete posts with media + caption + date.
- Analytics explains current posting pace, format mix and research signals.
- No weak/duplicate content is silently padded to hit a number.

## 6. Modelka AI validation

Do this separately from Michał.

Required:
- `COMFYUI_MODEL_WORKFLOW_FILE=./workflows/modelka_api.json`
- `COMFYUI_OUTPUT_DIR=...`
- ComfyUI API online

The workflow is fixed. Content OS only substitutes:
- `{{POSITIVE_PROMPT}}`
- `{{NEGATIVE_PROMPT}}`
- `{{SEED}}`
- `{{FILENAME_PREFIX}}`

Test ONE slot first:
Strategy -> Prompt Batch Agent -> fixed workflow -> ComfyUI queue -> collector -> AI Quality -> top options -> Copy -> Review.

Only after this works should a whole month be allowed to generate.

## 7. Telegram Review

Optional:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `CONTENT_OS_TELEGRAM_REVIEW_ENABLED=true`

It uses the same ReviewOption records as the dashboard.
Actions:
- reject
- more like this
- approve

No separate Telegram state should exist.

## 8. Publishing proof

Use the publishing-enabled test profile first (currently culinary policy).

Keep:
`CONTENT_OS_AUTOPUBLISH_ENABLED=false`

Test:
1. R2 staging.
2. One photo.
3. One carousel.
4. One Reel only after video pipeline is verified.
5. Confirm external platform IDs and Content OS state.
6. Test scheduler manually with `/api/scheduler/run-due`.

Only after repeated successful tests enable:
`CONTENT_OS_AUTOPUBLISH_ENABLED=true`

Michał and modelka policies should remain publishing-disabled until explicitly approved.

## 9. Research providers

Zero-key baseline:
- Polish calendar
- own Meta data where connected

Optional useful providers:
- Brave News: `BRAVE_SEARCH_API_KEY`
- Google Trends via SerpApi: `SERPAPI_API_KEY`
- rising-query discovery: `SERPAPI_DISCOVERY_SEEDS=4`
- Reddit: only after approved API/commercial access

Official Google Trends alpha and TikTok Research remain gated and are not required for Content OS to function.

## 10. What counts as success

The target is not "all buttons work".

The target is:

> Open Content OS, connect the archive, and receive a source-backed, performance-aware calendar with complete posts ready for approval, while the system continuously learns from results and keeps the future calendar filled.

Autopublishing is a separate proof milestone after the approval pipeline is trusted.
