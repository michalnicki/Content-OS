# Content OS roadmap

## V0.3 — integration foundation
- [x] OpenAI Responses API
- [x] Google Drive OAuth + upload client
- [x] Meta publishing adapter: Instagram photo/carousel/reel, Facebook Page text/photo
- [x] TikTok Content Posting adapter: photo/video/status
- [x] Cloudflare R2 publishing cache
- [x] Telegram bot client
- [x] ComfyUI local client
- [x] per-profile social account config
- [x] integrations dashboard + connection tests
- [x] unified publisher layer

## V0.4 — production publishing
- [ ] Meta OAuth from dashboard
- [ ] TikTok OAuth from dashboard
- [ ] scheduler + retry queue + persistent publish jobs
- [ ] platform-specific validation before publish
- [ ] Telegram approve/reject
- [ ] upload accepted masters to Drive
- [ ] publishing logs

## V0.5 — intelligence
- [ ] OpenAI Vision ingest
- [ ] perceptual similarity / clustering
- [ ] scoring + tags + carousel proposals
- [ ] Copy Studio -> save as draft
- [ ] style examples / learning from edits

## V1
- [ ] analytics ingestion
- [ ] recommendations / feedback loop
- [ ] cloud worker for scheduler
- [ ] PostgreSQL migration
- [ ] optional Tauri desktop wrapper
