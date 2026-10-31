# Content OS roadmap

## V0.4 — vertical autonomous slice
- [x] Tinder-style review foundation
- [x] approve / reject review options
- [x] Meta publishing adapter
- [x] scheduler foundation + error state
- [x] visual monthly calendar
- [x] analytics dashboard foundation
- [ ] Meta publication verified end-to-end on test account
- [ ] Telegram approve/reject

## V0.5 — intelligence
- [x] local OpenAI-compatible planner adapter
- [x] Vision ingest / AI Quality
- [x] semantic embeddings
- [x] Media Intelligence ranking and diversity
- [x] Strategy Engine
- [x] autonomous Session Planner
- [x] research provider architecture
- [x] Brave News + SerpApi Trends + GDELT fallback providers
- [x] fixed ComfyUI batch adapter
- [x] Copy Agent -> Review
- [ ] perceptual/visual near-duplicate clustering
- [ ] advanced generated-image identity/anatomy QA
- [x] stable theme classification from historical content
- [x] first frequency experiments from weekly total outcome

## V0.6 — autonomous operations
- [x] durable job queue
- [x] dependency-aware worker
- [x] rolling calendar replenishment
- [x] ComfyUI external-job polling
- [x] background maintenance indexing
- [ ] periodic research/performance refresh
- [x] dashboard worker diagnostics
- [x] configuration readiness + System Health report
- [ ] database migrations

## V1
- [ ] proven multi-profile autonomous publishing
- [ ] analytics recommendations / closed feedback loop
- [ ] Telegram mobile pilot
- [ ] PostgreSQL migration when needed
- [ ] storage retention / master archive automation
- [ ] optional desktop wrapper


## Canonical implementation order

Detailed acceptance criteria and remaining work live in `docs/EXECUTION_PLAN.md`.
Product behavior and binding decisions live in `docs/PRODUCT_CONTRACT.md`.

Do not redesign the fixed ComfyUI workflow policy or the human role: the user is the approval gate, not the daily editor.
