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


## Content Hub, multi-profile distribution and production reuse — binding decision (2026-11-02)

Content OS must treat **content production** and **publication/distribution** as separate entities. A user with multiple accounts must not automatically receive a separate content calendar and a separate production workload for every profile.

### Canonical content model

A single production becomes one reusable Content Item / Production object with:
- source brief / campaign / editorial intent;
- media master(s), edit lineage and production cost metadata;
- target audience / funnel stage / topic / format;
- canonical copy or copy variants;
- eligible destination accounts/platforms;
- per-destination publication state and platform-specific metadata.

One Content Item may create:
- one publication on one account;
- the same asset published to several accounts;
- a native collaboration/co-author post where the destination platform supports it;
- separate destination-specific copy/CTA variants over the same media;
- a lightweight derivative edit from the same production session;
- no reuse at all when audience/brand fit is weak.

**Production count and publication count are different first-class metrics.**
Example: one reel published collaboratively to two profiles = **1 production, 2 publications**.

The planner should optimize for the smallest reasonable number of unique productions that achieves the required channel coverage and business goals. It must never maximize content volume at the expense of an unrealistic operator workload.

### Account relationship graph

Cross-profile reuse is optional and configuration-driven. Content OS must not assume that accounts owned by the same customer are related.

Persist relationship metadata between profiles/accounts, for example:
- NONE / unrelated;
- WEAK / occasional reuse;
- PARTIAL / selected topic overlap;
- STRONG / shared audience or shared commercial funnel.

Relationship evidence/configuration should include:
- audience overlap;
- business relationship;
- shared products/services/campaigns;
- brand compatibility;
- allowed collaboration types;
- whether native co-author/collab posts are permitted;
- topics that may or may not cross between profiles.

A user must be able to manually create, edit or disable these relationships. The system may recommend a relationship from observed behavior/data, but must not silently create a permanent cross-brand rule.

### Reuse decision logic

Before proposing a new production, the planner must check whether an already planned/approved production can cover the need through one of these modes:
1. **NATIVE_COLLAB** — one platform-native co-author/collaboration publication.
2. **SAME_ASSET_SAME_MESSAGE** — same material and substantially same message across compatible destinations.
3. **SAME_ASSET_VARIANT_COPY** — same media, but destination-specific hook/copy/CTA because audience intent differs.
4. **DERIVATIVE_EDIT** — same shoot/source material, lightweight alternate cut/layout for another destination.
5. **SEPARATE_PRODUCTION** — required when audience, objective, brand or platform format differ too much.

Reuse is recommended only when it makes sense for the audience and business goal. Shared ownership or topical proximity alone is insufficient.

### Audience compatibility is mandatory

Content OS must distinguish between accounts with different primary audiences even inside one commercial ecosystem.

Regression example from the Metrohouse / Panorama Mickiewicza / Aurivon case:
- Metrohouse and Panorama can share consumer-facing property purchase/sales content because their audiences overlap strongly.
- Aurivon can share consumer-facing turnkey-finishing content with Panorama when the message is relevant to a home buyer.
- Aurivon B2B content such as "show apartment as a sales tool for developers" must **not** be automatically cross-posted to a consumer sales funnel merely because the same investment is involved.
- The same source footage may still be reused with a different message for each audience.

### Workload-aware planning

The planner must have a configurable production-capacity budget per operator/team and period.

Planning output must expose at minimum:
- planned publications;
- unique productions;
- reused publications;
- estimated production workload;
- reuse rate / publications avoided through reuse;
- overload warnings when the proposed calendar exceeds capacity.

When a user has limited capacity, Content OS should prefer:
- shared shoots;
- batch production;
- collab/cross-post where audience fit is valid;
- copy variants over separate shoots;
- reuse of existing approved media;
- fewer stronger productions over additional low-value content.

It must never hide workload by showing only publication totals.

### Review and calendar UX

Calendar/Review should visually group publications that originate from the same production. The user should be able to open one Production and see every destination variant.

A production card should show, for example:
- **1 production → 2 publications**;
- destination accounts;
- collaboration mode;
- per-destination copy/CTA;
- publication dates/statuses;
- whether a destination requires another edit.

Analytics must preserve this relationship so the system can learn whether reuse/collaboration actually improves reach, conversions or production efficiency.

### Acceptance / regression cases

1. Two unrelated profiles under one customer -> no automatic cross-post suggestion.
2. Two profiles with strong audience overlap and the same campaign objective -> planner proposes one shared production before creating two separate assets.
3. B2B and B2C profiles connected to the same project -> same source media may be reused, but incompatible messaging is not blindly cross-posted.
4. One collab reel published to two accounts -> UI reports 1 production and 2 publications.
5. Calendar with 46 publications and 44 unique productions -> system flags low reuse and, when possible, suggests future consolidation without automatically rewriting an already approved calendar.
6. User disables a profile relationship -> future planning stops using that relationship while historical publication lineage remains intact.
