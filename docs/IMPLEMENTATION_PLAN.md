# Content OS — implementation plan

Updated: 2026-10-31

This file is the execution order. Product decisions live in PRODUCT_CONTRACT.md.

## Target experience

The user should primarily do one thing: review ready posts.

Autonomous loop:
Research + account performance -> Strategy -> Editorial calendar -> Media selection or fixed ComfyUI generation -> AI Quality -> Copy -> Tinder Review -> Schedule -> Publish -> Analytics -> next strategy.

The dashboard is a control/observability surface, not a manual production workflow.

## Current vertical slice

### Implemented in code
- multi-profile FastAPI/SQLite foundation
- local + Google Drive media indexing
- Drive thumbnails and on-demand download
- durable ContentSession / PipelineJob queue
- dependency-aware stages and retries
- ResearchSignal store
- research providers: PL calendar, Meta history, Brave News, SerpApi Trends; gated Reddit / official Trends alpha / TikTok Research
- PerformanceSnapshot ingestion for Instagram
- Strategy Engine with theme scoring, deduped inputs and observed frequency optimization
- persistent EditorialSlot calendar
- rolling calendar extension
- local Vision AI Quality
- local semantic embeddings
- Media Intelligence with semantic relevance, quality, diversity and recent-use penalty
- one-call Session Prompt Agent for AI model
- one fixed ComfyUI workflow templating policy
- ComfyUI queue, history polling and output registration
- top review candidates + local Copy Agent
- slot-based Tinder Review backend and UI
- accepted option -> scheduled Post
- scheduler with opt-in autopublishing
- autonomous worker + replenishment behind safe feature flag
- visual monthly calendar
- Analytics view with KPI, themes, weekly performance and research signals

### Requires runtime verification
- actual LM Studio model names and JSON reliability
- embedding endpoint/model compatibility
- fixed modelka_api.json node placeholders
- ComfyUI output paths/custom nodes
- Meta permissions for media insights
- R2 public media delivery
- actual IG publication and carousel/reel behavior
- large Drive archive throughput
- visual quality thresholds on real photo archive

## Execution order from here

### P0 — make current vertical slice boot reliably
1. Add lightweight database migration/version mechanism before any future column changes.
2. Add startup configuration diagnostics for planner, vision, embeddings, ComfyUI, Drive, Meta, R2.
3. Add worker/pipeline diagnostics to dashboard.
4. Add integration smoke tests and deterministic test fixtures.
5. Verify no pipeline stage can silently advance after a failed dependency.

Exit: update -> start -> dashboard explains exactly what is ready/missing.

### P1 — Sunday local validation
1. Pull repository on Windows.
2. Configure local planner / vision / embedding models.
3. Point Content OS at real archive and/or Drive.
4. Run 20-image QA calibration; inspect false positives/false negatives.
5. Tune QA weights and minimum score.
6. Run semantic media searches against known photos.
7. Generate first 30-day Michał session.
8. Verify calendar, Review options and captions.
9. Connect fixed ComfyUI API workflow and validate one modelka slot end-to-end.

Exit: real 30-day reviewable calendar without manual curation.

### P2 — publishing proof
1. Test R2 staging.
2. Test culinary Instagram/Facebook publication first.
3. Verify external IDs and error behavior.
4. Keep CONTENT_OS_AUTOPUBLISH_ENABLED=false until repeated manual scheduler tests pass.
5. Enable scheduler after proven idempotent-enough behavior.

Exit: accepted test posts publish at the selected time without manual action.

### P3 — better intelligence
1. Add per-profile topic taxonomy/classifier so historical captions are mapped to stable themes.
2. Add image perceptual hashes / visual embeddings for near-duplicate detection.
3. Add stronger generated-image QA: identity, anatomy, hands/eyes/text/background artifacts.
4. Add format-specific performance models (photo/carousel/reel).
5. Add time-of-day/day-of-week experiments.
6. Incorporate Review feedback into strategy.
7. Measure frequency experiments using comparable observation windows and account-level outcome.

Exit: strategy improves from actual results rather than fixed heuristics.

### P4 — research expansion
1. Periodic Brave/Trends research refresh independent of calendar generation.
2. Reddit only after approved commercial access.
3. TikTok own-account stats where permitted; public trend sources only through compliant access.
4. Add source freshness decay and conflicting-signal handling.
5. Add niche source packs per profile.

Exit: each profile gets fresh, source-backed topic opportunities automatically.

### P5 — operational scale
1. Telegram Review backed by the same ReviewOption state.
2. background indexing while no GPU generation task is running
3. storage retention/cleanup rules and Drive master upload
4. PostgreSQL migration when SQLite becomes limiting
5. worker concurrency/resource locks for GPU-heavy tasks
6. audit log/cost accounting per session/provider/model

Exit: several profiles can run continuously with minimal human attention.

## Product guardrails
- Never pad the calendar with weak or duplicate content.
- Never invent trend evidence or analytics.
- One fixed ComfyUI workflow for the AI model profile.
- User approval is the default production gate.
- Research, posting frequency and topic mix are autonomous decisions.
- Dashboard should visualize important state; implementation details remain secondary.
- Code committed is not the same as runtime-tested.
