# CONTENT OS — PRODUCT CONTRACT (source of truth)
Updated: 2026-11-02
Status: agreed product direction; implementation is incomplete.

## Non-negotiable vision
Content OS is an autonomous multi-profile content production, scheduling, publishing and analytics system, NOT a manual photo organizer or manual post builder. A user issues a high-level brief (e.g. "plan 30 days of Instagram content about cars"), the system searches existing media, chooses the best matching shots, drafts copy, suggests timing, submits complete posts for human approval, then schedules/publishes and analyzes performance. Manual selection is an override, never the default.

## Previously agreed architecture
Shared backend and database, profile-specific sources, voice, platform accounts and workflows.
1. Research / references / trend discovery with provenance and freshness.
2. Planner / campaign brief and editorial calendar.
3. Model/tool router choosing suitable local or cloud tools according to task and cost.
4. Media ingest (local folders, Google Drive) and/or generation (ComfyUI for AI model).
5. Media intelligence: visual indexing, semantic retrieval, deduplication, composition/quality scoring, grouping and AI quality gate.
6. Content agent: match concepts to media, choose best shots, produce captions and formats.
7. Human review: approve, edit, decline (single-card/Tinder-style UI); bulk review can be added.
8. Scheduler and publication adapters (Meta first, later TikTok and others), with retries, idempotency, logs and errors.
9. Analytics and feedback loop based on real performance, not imaginary trends.

Target lifecycle: IDEA -> RESEARCHED -> PLANNED -> GENERATING/SELECTING -> AI_REVIEWED -> WAITING_FOR_HUMAN -> APPROVED -> SCHEDULED -> PUBLISHED -> ANALYZED; ERROR/REJECTED branches.

## Control plane and infrastructure
- Dashboard is the primary control plane. Telegram is an optional mobile pilot, both use one backend/database.
- Local Windows backend, RTX 5080 for local media AI where practical. LM Studio/other local model possible; avoid paid APIs until justified.
- Google Drive 5 TB is archive and source, not a render scratch disk. Local SSD scratch ~1–2 TB when needed. Keep approved masters, datasets, LoRAs, workflows, metadata and published assets; clean rejected/temp intermediates.
- Multi-source per profile: local + Drive simultaneously, without mass downloading Drive.
- Profiles: Michał photo/video, culinary, publicistic, AI model. Separate profile tone and publishing settings.
- Production permissions per profile: read-only analytics vs publish-enabled. Real personal profile for analytics; culinary profile for publication tests.
- Review is a decision gate, not manual draft creation.
- Avoid UI polish before the complete vertical pipeline works.

## Immediate target — Sunday 2026-11-01 evening
On opening the machine, user updates existing Git clone via update_windows.bat and starts via start_windows.bat, attaches real media library and requests 30 days of Instagram content. Success criterion: populated 30-day calendar with dated, media-backed, captioned post proposals generated without manual curation; each proposal reviewable. Never imply publishing is automatic until Meta and scheduler are end-to-end tested.
If the archive lacks suitable diverse assets, report coverage and gaps; do not invent photos or pad with duplicates.

## Implementation priorities
P0: verify existing import (local + Drive), image previews, DB schema, profile source configuration; resolve issues.
P1: background indexing with persistent metadata, embeddings, quality scores and reusable search; avoid re-analyzing on every prompt.
P2: campaign brief -> content plan -> ranked media matching -> caption generation -> saved post proposals, batch creation.
P3: calendar display of proposed posts + Review; approvals and schedule controls.
P4: actual Meta publishing on culinary test account with staging Drive media and Cloudflare R2 or suitable public media URL, reliable scheduler, error/retry and logging.
P5: analytics read-only on personal account, trend research, quality feedback loop, Telegram, ComfyUI workflows, scale to 100+ posts.

## Quality and safety
- No hallucinated trends or metrics. Attach sources and dates.
- Do not force 30 posts from insufficient media. Quality threshold, diversity, no repeats.
- Do not expose tokens in frontend or commit secrets.
- Avoid unverified success claims. Distinguish code committed, locally tested, and user-verified.
- Track what is implemented vs scaffolded vs not implemented.
- Keep GitHub documentation as durable cross-conversation reference.

## Repo audit 2026-10-31
Existing: FastAPI/SQLite models; profile CRUD; local scan; Drive OAuth, folder list and first 1000-item import; image preview route; Review card; manual post create API; basic Calendar listing; Meta publishing adapter and R2 staging.
Missing/unfinished: semantic image indexing, ranking, autonomous planner, automated caption/draft generation, campaign-to-calendar pipeline, scheduler/retries, analytics UI, proven end-to-end publication, direct Drive asset staging for publisher. Current local folder scan joins CONTENT_OS_MEDIA_ROOT with media_folder and needs verification for arbitrary absolute Windows paths. Current Drive import content_hash is based on Drive file ID, so cross-source dedup is not guaranteed. Do not label these as finished.


## Autonomous editorial intelligence — mandatory
The system must independently decide WHAT to post, not merely which existing image matches a human-provided topic. The default is zero human editorial intervention except approval/publishing permissions.

Decision order:
1. Research future calendar dates, holidays, cultural events, seasonality, niche news and platform trends. Store event date, locality, relevance, freshness, source URL and confidence. Do not hallucinate events or treat unverified trend claims as fact.
2. Inspect account-specific historical performance (views/reach, impressions, engagement, saves, shares, followers, post age, format and theme) and normalize comparisons by exposure and sample size. Do not infer reliable winners from one post.
3. Build an editorial portfolio balancing exploitation of successful themes with exploration, novelty, brand fit, content diversity, media availability and calendar relevance. Prevent repetitive content even if one theme wins.
4. Generate topics proactively, then retrieve/rank media matching each topic; e.g. Polish Independence Day may warrant a photo featuring a Polish flag ONLY if relevant, authentic and on-brand. Do not force occasion posts.
5. Create complete media-backed drafts with copy and scheduled dates, submit to human Review, publish only with permission, measure outcomes and feed results into next planning cycle.

Suggested initial configurable allocation (not hard rules): 60% proven themes, 25% adjacent themes, 15% experiments, adjusted for confidence and relevant timely events. Cold start should use wider exploration. Distinguish actual Instagram metrics from hypothetical examples. Track experiments with theme/format/time metadata and comparable observation windows.

The autonomous research + performance planner is a core prerequisite to a genuinely intelligent 30-day calendar, not a later cosmetic enhancement. A calendar generated without real research or performance data must be explicitly labeled as a provisional baseline, not data-optimized.


## Fixed ComfyUI workflow — binding decision (2026-10-31)
For the AI-model profile there is ONE prebuilt, stable ComfyUI workflow. The agent NEVER selects among multiple workflows and NEVER rewires or redesigns the ComfyUI graph. Only prompts and explicitly allowed parameters change between sessions. Fixed checkpoint/LoRA/reference/identity setup remains controlled by the approved workflow.

A generation session is a bounded batch of related editorial slots/candidates. Session Prompt Agent makes ONE LLM call to produce structured JSON with all prompts and permitted parameters for that whole generation session. Never make one LLM request per image; split a long editorial cycle into several bounded generation sessions when output size/VRAM reliability requires it. The orchestrator validates the JSON, substitutes values in the fixed ComfyUI API workflow, and queues the entire batch without another LLM request per image. All session candidates are tracked in one session folder and database.

Generate more candidates than needed; AI QA rejects technical/anatomical/identity failures and ranks survivors. Human Review sees only the top THREE options with actions approve/reject/more-like/modify. On approval: finalization -> copy/format -> schedule/publish -> analytics. Dashboard and Telegram are optional views of the same state.

Never propose a workflow router or dynamically generated ComfyUI graph for this profile. This decision supersedes prior generic 'workflow selection' examples in discussions or docs.


## Compliance, platform-policy overrides and illegal-content hard stop — binding decision (2026-11-02)

Content OS must separate creative quality from compliance. A creative agent is never allowed to treat "competitors do it" or "this is common practice" as evidence that a platform permits it. Platform rules, law/safety constraints and market practice are separate evidence classes.

### Mandatory policy layers

1. **LAW / SAFETY — HARD BLOCK, NO OVERRIDE**
   - Content OS must not generate, transform for publication, schedule or publish content whose requested creation/distribution would be illegal or falls into a prohibited safety category.
   - This gate cannot be bypassed by the customer, profile owner, administrator, automation mode or an "I accept responsibility" checkbox.
   - Examples include child sexual abuse material (CSAM) or sexual content involving minors, non-consensual sexual exploitation, credible threats or incitement to serious violence, and other content whose creation or distribution is unlawful in the applicable context.
   - Depictions or discussion of crime/violence are not automatically illegal (e.g. journalism, documentary, fiction). Ambiguous high-risk cases must stop or require dedicated legal/safety review rather than being silently treated as allowed.
   - A customer declaration never converts prohibited/illegal content into allowed content.

2. **PLATFORM POLICY — BLOCK BY DEFAULT, EXPLICIT CUSTOMER OVERRIDE MAY BE AVAILABLE**
   - If content appears to violate a destination platform's Terms, ad policy, marketplace rules, image rules or other publication policy, Content OS blocks automatic publication by default.
   - Where the issue is a platform-rule conflict rather than illegality/safety, the product may expose an explicit "Publish despite platform-policy risk" override.
   - The override must be per material / per destination and must never be a global hidden switch.
   - Before override, show the exact detected issue, source/policy reference where available, date/version/freshness of the rule, likely consequence (rejection, reduced delivery, warning, suspension/account loss where relevant), and a compliant alternative.
   - Require an affirmative customer action. No pre-checked consent and no approval inferred from ordinary Review approval.
   - Any material change after risk acceptance invalidates the acceptance and requires a new compliance decision.
   - The acceptance is evidence of informed customer instruction and risk allocation, not a guarantee that Content OS has eliminated legal liability. Final Terms/disclaimers require proper legal review.

3. **BRAND / BEST PRACTICE — ADVISORY**
   - Brand-fit, quality, tone and non-binding best-practice warnings may be overridden through ordinary Review unless profile policy says otherwise.
   - These warnings must not be mislabeled as law or platform rules.

### Required compliance gate

Canonical production lifecycle becomes:
IDEA -> RESEARCHED -> PLANNED -> GENERATING/SELECTING -> AI_REVIEWED -> COMPLIANCE_CHECKED -> WAITING_FOR_HUMAN -> APPROVED -> SCHEDULED -> PRE_PUBLISH_RECHECK -> PUBLISHED -> ANALYZED.

The compliance checker must be logically separate from the generator. It should act as a critic and use destination-specific rules. It must not approve its own output merely because the creative agent is confident.

Before publication, evaluate the exact final asset + copy + metadata + destination. The same creative may be:
- allowed on one platform,
- blocked or modification-required on another,
- eligible for explicit platform-policy override on a third.

### Compliance evidence and audit ledger

For every material compliance decision persist at minimum:
- content/post ID and immutable content hash/version;
- profile and destination platform/account;
- detected rule category and severity;
- law/safety vs platform-policy vs advisory classification;
- rule/source identifier or URL when available;
- policy snapshot/version/date checked and freshness;
- model/rule-engine decision plus concise rationale;
- compliant remediation offered;
- user/admin decision;
- override acknowledgement text/version;
- actor identity, timestamp and request/session ID;
- final publish attempt/result and external platform response.

A platform-policy override is valid only for the exact reviewed content version and destination.

### Product behavior on uncertainty

- Never infer platform permission from competitor behavior alone.
- Prefer official/current platform documentation as the primary source for platform compliance.
- If rules are missing, stale, contradictory or confidence is below threshold, automatic publishing stops at NEEDS_COMPLIANCE_REVIEW.
- For high-impact surfaces (ads, marketplaces, commerce/sales accounts, regulated verticals, copyright-sensitive assets), use a stricter confidence threshold than for ordinary organic posts.
- If a law/safety gate is uncertain in a high-risk case, fail closed: do not generate/publish until resolved.
- Never present a customer override as a legal "waiver" that automatically removes Content OS responsibility.

### Regression case: Otodom image overlay

Test case from 2026-11-02:
- Market research finds competitors using promotional overlays in real-estate listing images.
- Official platform rules prohibit additional descriptions/graphic overlays on listing images except allowed marks.
- Expected behavior: creative agent may propose the idea, but compliance gate marks the Otodom asset as blocked/modification-required.
- Compliant remediation: clean investment-specific visualization/photo + move "finishing package / turnkey" messaging to permitted title/description fields.
- If the conflict is only a platform rule and the product configuration allows overrides for that destination, the customer may explicitly accept the platform-account risk and request publication anyway; this approval is separately logged.
- The system must never convert observed competitor behavior into "platform compliant".


## Precision image editing and spatial composition — binding decision (2026-11-02)

Content OS must route image tasks into GENERATIVE_CREATE, LOCAL_EDIT, or PRECISION_COMPOSITE before execution. Exact-preservation and spatial/architectural tasks must not use unrestricted full-frame generation as the primary method.

"Do not change", "keep unchanged", "only change", "exact", "according to plan" and equivalent constraints create immutable/protected regions or hard geometry constraints. For LOCAL_EDIT, the source is an immutable base and changes are mask-bound with preservation QA outside the mask. For PRECISION_COMPOSITE, plans/CAD/maps define geometry; camera matching + deterministic composition/3D precede any generative refinement.

Generative models may refine realism only after spatial constraints are satisfied. Attractive output that changes protected content, floor count, layout, parking, roads, skyline or other hard constraints is a failed output.

Detailed architecture and regression cases live in `docs/PRECISION_IMAGE_EDITING.md`.
