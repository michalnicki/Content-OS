# CONTENT OS — PRODUCT CONTRACT (source of truth)
Updated: 2026-11-15
Status: agreed product direction; implementation is incomplete.

## Non-negotiable vision
Content OS is an autonomous multi-profile content production, scheduling, publishing and analytics system, NOT a manual photo organizer or manual post builder. A user issues a high-level brief (e.g. "plan 30 days of Instagram content about cars"), the system searches existing media, chooses the best matching shots, drafts copy, suggests timing, submits complete posts for human approval, then schedules/publishes and analyzes performance. Manual selection is an override, never the default.

## Binding commercial North Star — 2026-11-02

The long-term commercial product is an autonomous Marketing OS / SMM operating system built around a Campaign Core.

A high-level brief should be able to flow through:
Research -> Strategy -> Funnel -> Concepts -> Hooks/Scripts -> Production Plan -> Media acquisition (Library / record / stock / generation / hybrid) -> Quality -> Human Review -> editable Creative/Video assembly -> Organic/Paid distribution -> Performance/Revenue -> Learning.

Campaign becomes the parent business context. Posts, Reels, ads, graphics, brochures and future landing pages are outputs of a campaign.

Commercial product modules are intentionally separated:
- Commercial Creative Studio: built-in, simple layer-based static graphic composition (BrandKit, deterministic text/logo/CTA) plus optional professional Photoshop handoff;
- Video Studio / AI Video Orchestration: a source-linked, editable rough-cut plan that can be handed to professional external NLEs (e.g. Resolve/Premiere), rather than a full Content OS NLE;
- Private Creator Studio: operator-only AI creator/modelka production line, isolated from ordinary commercial onboarding and defaults.

The private AI creator remains an important internal vertical and may reuse shared infrastructure, but it is NOT the primary commercial product surface. Creator-specific content tiers, monetization and ComfyUI identity rules must not leak into normal customer workflows.

See `docs/MARKETING_OS_NORTH_STAR.md` and the approved 2026-11-15 direction in `docs/CREATIVE_STUDIO_AND_EDITOR_INTEGRATIONS_DIRECTION.md`. Narrative-aware AI video editing is a feasibility proposal, not an implemented or guaranteed capability.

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

Target lifecycle: IDEA -> RESEARCHED -> PLANNED -> GENERATING/SELECTING -> AI_REVIEWED -> COMPLIANCE_CHECKED -> WAITING_FOR_HUMAN -> APPROVED -> SCHEDULED -> PRE_PUBLISH_RECHECK -> PUBLISHED -> ANALYZED; ERROR/REJECTED/NEEDS_COMPLIANCE_REVIEW branches.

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

Generate more candidates than needed; AI QA rejects technical/anatomical/identity failures and ranks survivors. Human Review sees only the top THREE options with actions approve/reject/more-like/modify. After creative selection: finalization -> copy/format -> compliance/final confirmation -> schedule -> pre-publish recheck -> publish -> analytics. Dashboard and Telegram are optional views of the same state.

Never propose a workflow router or dynamically generated ComfyUI graph for this profile. This decision supersedes prior generic 'workflow selection' examples in discussions or docs.


## Private AI creator vertical — binding update (superseded commercial priority on 2026-11-02)

The AI creator profile ("modelka") remains an important private/operator production vertical. It is no longer the primary commercial product definition. General social-media and marketing functionality is the commercial product; creator-specific logic must remain isolated behind profile policy/feature boundaries while reusing shared Campaign, Review, Library, Analytics and worker infrastructure.

Current binding policy for the AI creator:
- content language: English;
- target market / research region: US-first with global relevance;
- operator timezone: Europe/Warsaw;
- audience / publishing timezone: America/New_York;
- allowed formats: photo, carousel, reel;
- current production workflow remains ONE approved fixed ComfyUI STILL workflow until locally validated;
- current generated social slots default to content tier SFW_ACQUISITION;
- publishing remains disabled until platform-specific E2E tests succeed.

Content tiers are domain data, not UI labels:
STANDARD, SFW_ACQUISITION, TEASER, SUBSCRIBER, PPV, CUSTOM.
The current autonomous social pipeline only assigns SFW_ACQUISITION automatically for the AI creator. Premium tiers require explicit platform/monetization workflows before autonomous use.

Review feedback behavior:
- APPROVE -> scheduled post;
- REJECT -> rejected option;
- MORE_LIKE_THIS -> for generative profiles create a tracked revision generation session using the source option and brief, then Comfy -> QA -> Copy -> Review;
- MODIFY remains direct copy editing; MODIFY_CREATIVE is reserved for natural-language regeneration.

Telegram Review must expose up to the same top three options as Dashboard and support local video review delivery.

Archived generated masters:
- approved/scheduled/published assets are uploaded to the configured Google Drive master archive;
- after publication/analysis, archive confirmation and retention window, the local master may be evicted from SSD;
- the Asset database record and Drive identity must remain so the master can be materialized on demand.

Future extensions, in order after STILL E2E validation:
1. Visual Reference library / Reference Agent.
2. Dedicated I2V pipeline with one approved workflow for that production line.
3. Motion-reference production line.
4. Platform variants and monetization adapters.
5. Revenue/conversion analytics feeding Strategy Engine.


## Compliance and platform-policy enforcement — binding decision (2026-11-04)

Content OS must separate creative quality from compliance. Competitor behavior and common market practice are not evidence that a platform permits an action. Compliance is destination-aware and has three non-equivalent classes:

1. **LAW / SAFETY — HARD BLOCK, NO OVERRIDE**
   - Content OS must not generate, transform for publication, schedule or publish content whose requested creation or distribution would be illegal or falls into a prohibited safety category.
   - No customer, owner, administrator, developer mode, automation mode or acknowledgement can bypass this gate.
   - Context matters: journalism, documentary or fiction involving crime or violence is not automatically unlawful. Ambiguous high-risk cases stop or enter dedicated legal/safety review rather than being approved by keyword matching.
2. **PLATFORM POLICY — CONFIRMED VIOLATION**
   - When Content OS has high confidence that the exact final content violates a specific destination policy, Content OS must not perform the external publish or write.
   - No user acknowledgement or override may force Content OS to perform that external action.
   - The user may edit the content, keep it as a draft or export it where appropriate.
   - Ads are stricter: a confirmed platform-policy violation is never submitted by Content OS.
3. **PLATFORM POLICY — UNCERTAINTY / RISK**
   - When evidence is incomplete, stale, contradictory or below the confirmed-violation threshold, the user may explicitly accept the disclosed risk during Human Review or final pre-publish confirmation.
   - Content OS must show the warning, policy evidence/freshness, likely consequence and a compliant alternative, then require acknowledgement separate from ordinary creative approval.
   - The acknowledgement is valid only for the exact content version and Destination. Any relevant edit or Destination change invalidates it.
   - The actor, acknowledgement text/version, policy evidence, content hash/version, Destination and timestamp must be persisted.

Brand, quality and non-binding best-practice warnings remain ordinary advisories; they are not a fourth compliance class and must not be mislabeled as law or platform policy.

Compliance enters the target lifecycle after AI_REVIEWED and runs again at PRE_PUBLISH_RECHECK immediately before the external action.

The compliance checker is logically separate from the generator. Immediately before publisher handoff it must re-evaluate the exact final assets, copy, metadata/hashtags/links/CTA, Destination/account and content surface. This prevents an approved copy, asset variant, Destination or acknowledgement from being changed or reused after the decision.

For every material decision, persist the content/version hash, profile, Destination/account, classification and severity, rule/source, policy date/version/freshness, confidence and rationale, remediation, actor decision/acknowledgement, request/session ID, timestamps, publish attempt/result and provider response. Prefer official current platform documentation. High-impact surfaces such as Ads, marketplaces, commerce, regulated verticals and copyright-sensitive assets use stricter confidence thresholds.

Regression case: if official Otodom rules prohibit promotional overlays on listing images, competitor examples do not make the overlay compliant. Content OS blocks the external write for that confirmed violation and offers a clean image plus permitted title/description placement; it does not offer an override to publish the violating asset.


## Precision Image Editing — binding module boundary (2026-11-04)

Precision Image Editing is a separate asset-level editing module and production line for inpainting, object replacement/removal, background replacement, relighting, cleanup, outpainting/extension, controlled local edits and geometry/spatially constrained edits.

It does not replace or alter the approved fixed modelka STILL workflow, the current ComfyUI contract or Commercial Creative Studio. Commercial Creative Studio remains responsible for layout, typography, BrandKit, CTA and final deterministic composition.

Within this module, exact-preservation and spatial tasks must use bounded or deterministic workflows rather than unrestricted full-frame generation. Protected regions, masks and hard geometry constraints are first-class inputs; a visually attractive result that violates them fails QA.

Every edit creates a new Asset/AssetRevision. Lineage must include the parent asset, edit instruction, mask/reference inputs, workflow/tool/version, provenance and QA result. Named tools and models are candidates until explicitly approved; commercial defaults require license, quality and operational review.

Detailed architecture and regression cases live in `docs/PRECISION_IMAGE_EDITING.md`.


## Content hierarchy, distribution and reuse — binding decision (2026-11-04)

The canonical content hierarchy is:

Workspace -> Campaign -> ContentItem -> PublicationVariant -> Destination.

- Workspace is the tenant and permission boundary.
- Campaign captures why and what business/content initiative exists.
- ContentItem is the canonical reusable content object.
- PublicationVariant is the profile/platform/Destination-specific representation of a ContentItem.
- Destination is the concrete publishing target, account or surface.
- Production describes how ContentItems and assets were produced. It is process, execution and artifact history, not a competing parent domain level.

One ContentItem may have one PublicationVariant, several compatible destination variants, a native collaboration/co-author representation where supported, or no reuse when audience, objective, brand or format fit is weak. Production effort and publication count remain separately measurable; for example, one reusable reel may be one ContentItem backed by one production effort and two PublicationVariants.

### Cross-profile reuse boundary

Profiles are isolated by default. Cross-profile reuse is allowed only inside the same Workspace, only when explicitly enabled, and only through configured profile relationships and permissions. No cross-workspace reuse is allowed for now.

An allowed relationship may permit reuse of assets, references, approved ContentItems or explicitly permitted derivatives. It must not automatically merge or share analytics, publishing permissions, ProviderConnections/accounts, profile-specific Brand Brain, or profile-specific policy/settings.

Relationship configuration may record NONE / WEAK / PARTIAL / STRONG overlap, audience and campaign fit, allowed/blocked topics, permitted reuse modes and native-collaboration permission. Shared ownership alone never creates a relationship. Users must be able to create, edit or disable it, and historical lineage remains after it is disabled.

### Reuse and workload planning

Before commissioning new production, the planner may evaluate permitted assets/references and compatible approved ContentItems and choose among:

1. **NATIVE_COLLAB** — a supported platform-native co-author/collaboration representation.
2. **SAME_ASSET_SAME_MESSAGE** — the same asset and substantially the same message for compatible Destinations.
3. **SAME_ASSET_VARIANT_COPY** — the same media with Destination-specific hook/copy/CTA.
4. **DERIVATIVE_EDIT** — a permitted lightweight alternate cut/layout derived from shared source material.
5. **SEPARATE_PRODUCTION** — required when audience, objective, brand, policy or format fit is insufficient.

The rationale must explain why reuse is or is not selected. Planning must expose ContentItem count, PublicationVariant/publication count, production execution/session count, reused publications, reuse rate, estimated production workload and capacity overload. It may recommend batching or consolidation, but must not silently remove or rewrite approved content.

Calendar and Review should group destination variants by ContentItem, allow destination-specific approval/rejection and invalidate dependent approvals when the canonical material changes. Analytics remains per PublicationVariant/Destination while retaining ContentItem and Campaign context; reuse never merges profile analytics.

Required regression cases include isolated/unrelated profiles, same-Workspace opt-in relationships, B2B/B2C message separation, native collaboration, Destination-specific copy, disabled relationships, overload reporting and preservation of historical lineage. The Metrohouse / Panorama Mickiewicza / Aurivon case remains a reference fixture for selective audience-aware reuse, not a hard-coded business rule.
