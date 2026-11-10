# Content OS roadmap

## V0.4 — vertical autonomous slice
- [x] Tinder-style review foundation
- [x] approve / reject review options
- [x] manual Review copy editing + MODIFY feedback
- [x] Meta publishing adapter
- [x] scheduler foundation + error state
- [x] visual monthly calendar
- [x] analytics dashboard foundation
- [ ] Meta publication verified end-to-end on test account
- [x] Telegram approve/reject

## V0.5 — intelligence
- [x] local OpenAI-compatible planner adapter
- [x] Vision ingest / AI Quality
- [x] Visual Intelligence v2 foundation (versioned rubrics, durable artistic/contextual evaluation, Library evidence; real-model/large-library calibration pending)
- [x] semantic embeddings
- [x] Media Intelligence ranking and diversity
- [x] Strategy Engine
- [x] autonomous Session Planner
- [x] research provider architecture
- [x] Brave News + SerpApi Trends + GDELT fallback providers
- [x] fixed ComfyUI batch adapter
- [x] Copy Agent -> Review
- [x] perceptual near-duplicate filtering (dHash)
- [x] generated-image anatomy/artifact QA + optional identity reference
- [x] stable theme classification from historical content
- [x] first frequency experiments from weekly total outcome

## V0.6 — autonomous operations
- [x] CI compile / JS / unit / API smoke
- [x] durable job queue
- [x] dependency-aware worker
- [x] rolling calendar replenishment
- [x] ComfyUI external-job polling
- [x] background maintenance indexing
- [x] periodic research/performance refresh
- [x] dashboard worker diagnostics
- [x] configuration readiness + System Health report
- [x] database migration framework

## V1
- [x] Slice F multi-profile orchestration foundation (existing pipeline grouping, directional permissions, calendar/reuse evidence; real workload/materialization acceptance pending)
- [ ] proven multi-profile autonomous publishing
- [ ] analytics recommendations / closed feedback loop
- [ ] Telegram mobile pilot
- [ ] PostgreSQL migration when needed
- [x] storage retention + optional generated-master Drive archive foundation
- [ ] optional desktop wrapper
- [x] Production Artifacts / Production Board foundation (Slice E; scripts, lifecycle, Asset reconnection, QA/Review handoff)
- [x] E2 Identity Foundation / Character Library (IdentityProfile, consent, references, profile availability/defaults, artifact/run selection; E3 execution follows)
- [x] E3 fixed identity-controlled still execution contract (production action, LoRA/reference mapping, QA/Review, restart/provenance; real GPU/identity quality acceptance pending)
- [ ] authorized voice profiles / voice cloning adapters
- [ ] talking-avatar generation -> QA -> Review
- [ ] driving-video character replacement -> QA -> Review


## Active milestone — 2026-11-10

**Rolling Autonomy / Content Orchestration is ACTIVE.**

Slice G Command Center v1 now uses persisted orchestration state and existing Content Run
APIs. See `docs/COMMAND_CENTER_V1.md` for the separate 15-point acceptance matrix. Real
workstation/model-quality, large-Library, multi-profile workload and downstream provider
acceptance remain open; implementation presence is not whole-milestone production acceptance.

Core Daily Workflow v1 is acceptance-closed and now maintenance-only unless a regression blocks the active milestone.

Current scope, architecture decisions and implementation order live in `docs/CURRENT_MILESTONE.md`. Read it before selecting new work.

## Canonical implementation order

Detailed acceptance criteria and remaining work live in `docs/EXECUTION_PLAN.md`.
Product behavior and binding decisions live in `docs/PRODUCT_CONTRACT.md`.

Do not redesign the fixed ComfyUI workflow policy or the human role: the user is the approval gate, not the daily editor.
