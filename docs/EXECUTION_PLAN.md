# Content OS — execution plan

Updated: 2026-11-09
Purpose: implementation order and acceptance criteria. PRODUCT_CONTRACT.md remains the product source of truth.

**Current active milestone:** Rolling Autonomy / Content Orchestration. Binding current scope and slice order live in `docs/CURRENT_MILESTONE.md`. Older stage descriptions below remain architectural history/context unless they conflict with the active milestone document.

## Slice G — implemented control/observability boundary

`docs/COMMAND_CENTER_V1.md` describes the upgraded existing Command Center: retained-key
Content Run creation, persisted Slice F allocation/progress, current blockers and links to
canonical Review/Production/Calendar. No second engine or publishing permission is added.
The separate 15-point acceptance matrix keeps real workstation/large-Library/model-quality,
Identity GPU, multi-profile workload and provider E2E acceptance open.

## North star
The user should only need to review/approve content. Everything before Review and, once explicitly enabled, everything after Review should be autonomous.

Canonical loop:
Brief -> Research -> Performance ingest -> Strategy -> Funnel -> Concepts / Scripts -> Production plan -> Media acquisition (Library / record / stock / generation / hybrid) -> Quality -> Compliance -> Review -> editable Creative / Video assembly -> Final QA -> Pre-publish compliance recheck -> Publish / Ads -> Analytics / Revenue -> feedback -> replenishment.

## Stage A — Sunday-ready vertical slice
Status: acceptance-closed / maintenance context. It no longer blocks Rolling Autonomy unless a regression directly blocks the active milestone.

Acceptance criteria:
- application boots after update_windows.bat/start_windows.bat;
- at least one profile can have its real media source attached;
- Vision/indexing can process a resumable sample without manual per-file work;
- research + owned performance produce a strategy;
- strategy creates a visible 30-day editorial calendar;
- existing-media profile automatically ranks/selects matching media;
- AI creator uses one fixed ComfyUI API workflow, prompt substitution only;
- Quality creates up to three viable Review options and drops weak outputs;
- Copy is generated from final media + strategy context;
- Review exposes approve/reject/more-like;
- approval materializes a scheduled post;
- calendar and analytics visualize real database state;
- publishing remains opt-in until an end-to-end culinary test succeeds.

## Stage B — runtime hardening
1. Run CI on every push: Python compile, JS syntax, tests, API smoke.
2. Local preflight: one command reports model/config/path/pipeline blockers.
3. Make all long jobs resumable and idempotent.
4. Persist meaningful errors and show them in System Health.
5. Avoid duplicate sessions, posts and publish retries.
6. Validate timezone handling with Europe/Warsaw.
7. Verify large Drive library indexing and cross-source deduplication.
8. Add controlled cleanup policy for render scratch/cache.
9. Move SQLite -> PostgreSQL only when concurrent workload makes it necessary, not before.

## Stage C — research intelligence
Provider hierarchy:
- owned Instagram/Facebook performance: primary account-specific evidence;
- verified calendar/events: time-sensitive editorial context;
- Google Trends via approved/available provider (currently SerpAPI where configured; official API gated): seedless Trending Now for current discovery, time-series for tracked topics, and related rising queries for adjacent discovery;
- Reddit Data API only with approved access;
- Brave Search explicit trend/breaking classifications plus Brave News Search when configured;
- GDELT news momentum as public no-key fallback;
- TikTok API for Business Discovery for commercial trending search keywords when approved discovery access is configured;
- TikTok Research only if research access is legitimately available; do not depend on it commercially.
- Brave Search can provide lower-confidence public Reddit/TikTok discovery without pretending to expose platform engagement telemetry.

Rules:
- normalize all providers to ResearchSignal;
- retain provenance, timestamps, confidence and source links;
- synthesize evidence before Strategy;
- never promote a single noisy source into a “trend”;
- topic discovery must expand beyond static profile description;
- stale signals decay;
- Strategy consumes the deterministic Trend Engine assessment (status, 0-100 score, confidence, confirmation and direction) instead of independently summing raw provider scores; raw provider rows remain provenance/evidence, while verified calendar events remain separate editorial context.

## Stage D — performance learning
1. Ingest IG/FB snapshots repeatedly, preserving comparable observation windows.
2. Classify posts into stable themes.
3. Optimize theme mix from owned results + market signals + human Review feedback.
4. Optimize format mix separately.
5. Optimize posting time separately.
6. Optimize frequency from total account outcome, not only average views/post.
7. Maintain exploration so a temporary winner cannot monopolize the feed.
8. Add explicit experiments and confidence intervals once enough observations exist.
9. Display why strategy changed in Analytics.

## Stage E — Media Intelligence
1. Incremental Vision metadata + quality.
2. Local text embeddings over visual descriptions/tags.
3. Semantic retrieval with keyword fallback.
4. Recent-use penalty.
5. Diversity / near-duplicate filtering.
6. Per-slot quality and relevance ranking.
7. Later: perceptual hashes and image embeddings for stronger visual duplicate detection.
8. Later: video scene/keyframe indexing and video quality.
9. Never force a slot when media coverage is weak; expose a gap.

## Stage F — AI creator / ComfyUI
Binding rule: one approved fixed workflow.
- A long editorial cycle is split into bounded generation sessions. Session Prompt Agent emits one structured prompt batch per generation session, never one LLM request per image.
- Content OS substitutes allowed fields only.
- Queue all candidates through the same fixed ComfyUI API workflow. Generation sessions are serialized and LM Studio / ComfyUI hand off GPU memory.
- Collect outputs automatically.
- AI QA checks technical quality, anatomy/artifacts, identity consistency, aesthetic quality, brief fit and similarity.
- Keep top candidates only.
- Review sees maximum three options.
- Rejected/temp generations are eligible for cleanup after retention window.

Required local validation:
- final workflow JSON exported in API format;
- node placeholders verified;
- custom nodes/models present;
- COMFYUI_OUTPUT_DIR correct;
- batch throughput and VRAM behavior measured on RTX 5080;
- identity QA model selected and tested.

## Stage G — Review
Primary user surface.
Each card should show:
- actual media;
- generated copy;
- date/platform/format;
- concise rationale/strategy signal;
- QA score;
- up to three variants.

Actions:
- approve;
- reject;
- more like this;
- modify copy directly in Review; broader natural-language creative correction can come later.

Any relevant asset, copy, metadata or Destination edit invalidates the prior compliance result and any uncertainty/risk acknowledgement. Re-run the destination-aware check before scheduling.

Feedback is persisted and feeds Strategy.

## Stage H — scheduling and publishing
Binding prerequisite: scheduling requires a valid compliance decision for the exact version and Destination. A confirmed platform-policy violation cannot become an external write; uncertainty/risk requires the exact-version/Destination acknowledgement. Recheck the final assets, copy, metadata and Destination immediately before publisher handoff.

1. Approval creates SCHEDULED post.
2. Scheduler is idempotent and has explicit PUBLISHING state.
3. Per-profile publishing permission is mandatory.
4. Meta first.
5. End-to-end publication test on culinary profile before enabling global autopublish.
6. Google Drive assets are materialized before R2 staging.
7. Log external IDs and provider responses.
8. PublicationAttempt ledger separates safe staging retries from ambiguous remote calls. Ambiguous failures become PUBLISH_UNKNOWN and require explicit reconciliation; never blindly auto-retry.
9. TikTok publishing only after account/app requirements are satisfied.

## Stage I — Dashboard / Analytics
Keep high-information visuals; avoid decorative UI.

Review:
- one decision surface.

Calendar:
- month grid;
- status colors;
- planned/production/quality/review/scheduled/published/error;
- later drag/drop only if it improves override workflow.

Analytics:
- views/reach/saves/shares/follows;
- strongest themes;
- format performance;
- weekly posting frequency vs total outcome;
- strategy recommendation + confidence;
- research signals/provenance;
- experiment results;
- future: follower/revenue/conversion metrics where available.

System:
- active pipeline sessions and stages;
- health warnings;
- provider/model readiness;
- calendar coverage;
- failed jobs.

## Stage J — rolling autonomy
- Autonomy is enabled per profile.
- Replenishment keeps configurable future coverage (default >=21 days).
- Research/performance refresh independently from content generation.
- Background indexing continues when GPU is idle.
- Avoid generating a new cycle while one is active.
- Existing planned coverage pushes the next cycle forward.
- User can disable autonomy or publishing independently.

## Stage K — mobile control
Telegram is an optional second client over the same backend.
- daily/exception notifications;
- Review cards;
- approve/reject/more-like;
- pipeline failure alerts;
- no separate Telegram-only state.

## Do not do
- no dynamic ComfyUI workflow router for the AI model profile;
- no manual labeling of thousands of assets;
- no fixed posting frequency as the default strategy;
- no fake trend data;
- no “30 posts at any cost” if quality/media is insufficient;
- no UI-first work that is disconnected from persisted backend state;
- no autopublishing on the personal account before tested permissions and E2E publication.

## Local validation sequence
When the workstation is available:
1. update_windows.bat
2. start_windows.bat
3. python scripts/preflight.py
4. verify profile policies
5. connect/index real media source
6. start local planner/vision/embedding models
7. verify ComfyUI only for AI creator profile
8. run one manual autonomous session
9. inspect pipeline monitor and calendar
10. inspect Review output
11. approve one culinary test post
12. run scheduler manually
13. verify remote Meta post and captured external ID
14. enable publishing only for the tested profile
15. enable rolling autonomy profile by profile


## Private AI creator local validation track — 2026-10-31

This operator-only track validates the private AI creator production line and shared infrastructure. It does not define the primary commercial product, set ordinary customer defaults or replace the commercial execution sequence.

### Creator P0 — STILL E2E
- [x] EN / US-first policy and split operator/audience timezone.
- [x] photo + carousel + Reel declared as profile capabilities.
- [x] Reel generation capability-gated until a dedicated video pipeline is proven.
- [x] content tiers persisted through EditorialSlot -> Review -> Post.
- [x] MORE_LIKE_THIS creates a tracked revision generation session.
- [x] Telegram can deliver up to three Review options and local video.
- [x] published + Drive-archived generated masters can be evicted from SSD while retaining Asset identity.
- [ ] export and attach the real local ComfyUI STILL API workflow JSON.
- [ ] run Content OS -> ComfyUI -> collector -> generative QA -> TOP3 -> Review on the RTX 5080.
- [ ] calibrate identity/anatomy/realism thresholds against MASTER FACE.
- [ ] validate generation throughput and VRAM handoff.

### Creator P1 — reference intelligence
- [x] ReferenceItem is separate from publishable Asset.
- [x] reference API/search exists and Creative Planner can consume selected reference context.
- [ ] autonomous visual-reference discovery/providers with provenance and usage metadata.
- [ ] reference embeddings and stronger visual similarity.

### Creator P2 — video
- [ ] one approved I2V workflow for the I2V production line.
- [ ] final video QA.
- [ ] only then enable CONTENT_OS_AI_CREATOR_REEL_PIPELINE_ENABLED=true.
- [ ] later: separate approved motion/performance-transfer line.

### Creator P3 — monetization
- [x] business-event ledger and creator funnel/revenue analytics foundation.
- [x] Strategy Engine accepts confidence-gated business signals.
- [ ] platform/publication variants per master content.
- [ ] monetization-platform adapter(s) and tracking attribution.
- [ ] automated conversion/revenue ingestion and LTV.
- [ ] only after evidence: stronger revenue optimization weight.

### Binding guardrails
- Current creator generation line remains SFW-only and uses one approved fixed STILL workflow.
- Declaring Reel as an allowed profile format does not imply current STILL generation can produce video.
- Premium content tiers are domain-ready but are not autonomously generated/published until their explicit production and publishing workflows exist.
- Never enable modelka publishing or global autonomy solely because code/CI is green; local E2E and account-level publication tests remain required.


## Commercial cloud-safe sequence — 2026-10-31

This sequence is intentionally executable in Codex Cloud / Render without local RTX, ComfyUI, LM Studio or real Meta credentials.

### C0 — preview/demo fixtures
Goal: make Render preview visually useful without private local media.
- [ ] seed deterministic demo profiles, assets, posts, calendar entries, review cards, analytics snapshots and Ads recommendations;
- [ ] use bundled/local fixture media safe for repository inclusion;
- [ ] preview/demo data must be clearly isolated from production data;
- [ ] add one-command reset/reseed;
- [ ] Chromium smoke should verify media actually renders, not only layout width.

### C1 — workspace/auth/tenant domain
Goal: prevent future customer data mixing.
- [ ] User / Workspace / WorkspaceMember models;
- [ ] Profile belongs to Workspace;
- [ ] migration path for current single-user data into one default workspace;
- [ ] workspace-scoped service/query helpers;
- [ ] role foundation: owner/admin/member/reviewer;
- [ ] audit-sensitive actions attributed to actor/workspace;
- [ ] no customer-facing auth provider integration required yet; CI may use deterministic fake identity.

### C2 — provider connection abstraction
Goal: remove developer credentials from customer UX.
- [x] ProviderConnection domain model;
- [x] capability model: analytics, publish, ads_read, ads_write;
- [x] OAuth state/session abstraction;
- [x] token metadata/lifecycle interface without storing secrets in browser;
- [x] fake provider adapter for CI and preview;
- [x] disconnect/reconnect/error states;
- [x] connection readiness surfaced in System.

### C3 — commercial onboarding UI
Goal: normal SaaS connection flow.
- [ ] first-run workspace/profile wizard;
- [ ] Connect Instagram / Facebook / Ads buttons;
- [ ] capability selection;
- [ ] fake OAuth round-trip in preview;
- [ ] provider connection health and reconnect UX;
- [ ] no App ID/App Secret fields for normal customers;
- [ ] browser smoke desktop/mobile for full onboarding path.

### C4 — Meta integration preparation
Cloud-safe part only until credentials/App Review are available.
- [ ] concrete Meta adapter interface mapped to current Meta API requirements;
- [ ] callback routes and secure state validation;
- [ ] permission/capability mapping;
- [ ] App Review checklist and required screencast test flow;
- [ ] keep real token exchange disabled/unconfigured in preview.

### Local / credential gates
Do not claim complete without external validation:
- actual Meta OAuth with production app;
- Meta Advanced Access/App Review;
- real Instagram publishing;
- real Facebook Page publishing;
- real Ads account read/write;
- ComfyUI/RTX worker pipeline.


### C5 — Creative Engine foundation

Goal: produce campaign graphics that look like deliberate brand design, not one-shot AI image generations.

Prerequisites:
- C1 tenant isolation merged and stable;
- C2 ProviderConnection stable;
- C3 onboarding stable enough to carry BrandKit/profile configuration.

Cloud-safe first milestone:
- BrandKit + Creative DNA data model;
- CreativeBrief / CreativeSpec / CreativeVariant;
- rule-based LayoutFamily / LayoutRecipe;
- layered renderer proof of concept;
- repository-safe demo brand;
- 1:1, 4:5 and 9:16 output;
- deterministic typography and logo placement;
- basic Brand QA and anti-slop QA;
- Review integration for rendered variants.

Do not require RTX/ComfyUI for the composer foundation.

Generative asset backends come after the layered composer works. They remain adapters used for visual assets, not the default final campaign renderer.

Local/advanced follow-up:
- candidate ComfyUI/Qwen-Image/FLUX-class asset generation or editing;
- model/license benchmark;
- product scene generation;
- reference-controlled imagery;
- performance feedback from organic/Ads into Creative Direction selection.


## Long-term Marketing OS expansion — 2026-11-02

This section records the product direction agreed after the commercial SaaS foundation work. It does not replace the near-term C3 -> C4 -> C5 sequence.

Detailed source of truth: docs/MARKETING_OS_NORTH_STAR.md.

### M0 — Campaign Core foundation

Goal: make Campaign the durable parent context for commercial marketing work inside a Workspace.

Future scope:
- canonical Workspace -> Campaign -> ContentItem -> PublicationVariant -> Destination relationships;
- Production execution/artifact history without introducing a competing Production parent;
- Campaign model and lifecycle;
- objective / offer / audience / market;
- research evidence;
- strategy / funnel graph;
- concepts / hooks / scripts / CTA;
- production requirements;
- links to posts, ads, creative/video/web outputs;
- experiments;
- performance / conversion / revenue outcomes;
- durable learnings.

Do not create a monolithic marketing-agent blob. Campaign should coordinate specialized services.

### M1 — Production Planner

Goal: convert approved campaign concepts/scripts into structured, source-agnostic production plans.

Required concepts:
- scenes/shots;
- purpose / VO / dialogue;
- duration;
- framing/motion;
- required visual;
- acceptable source modes;
- QA state;
- replacement options.
- same-Workspace reuse evaluation only where explicit profile relationships/permissions allow it;
- production workload/capacity and incremental effort estimates.

Supported source modes:
- existing Library;
- record/upload by customer;
- licensed stock;
- generative media;
- hybrid.

### M2 — Stock provider abstraction

Goal: let Content OS search/acquire legal stock without coupling to a single vendor.

Requirements:
- StockProvider interface;
- search/preview/select/license/acquire boundary where provider allows it;
- provenance;
- external source ID/URL;
- license/commercial-use metadata;
- attribution requirements;
- acquisition timestamp.

Never scrape or silently reuse unknown-license media.

### M3 — Scene-level generative media

Goal: generate missing shots/scenes without regenerating accepted material.

Requirements:
- GenerativeMedia adapter;
- prompts derived from Campaign + BrandKit + scene;
- provenance/model/license/cost metadata;
- QA before acceptance;
- scene-level regenerate / replace;
- optional customer-recorded replacement.

### M4 — AI Video Orchestration / professional editor handoff

**Future milestone / updated 2026-11-15 product direction.** Do not build an in-house professional NLE as the default. The former browser/desktop multi-track NLE plan is superseded by `docs/CREATIVE_STUDIO_AND_EDITOR_INTEGRATIONS_DIRECTION.md`.

Goal: preserve a structured, source-linked edit decision plan (clips, source timecodes, ordering, captions, B-roll and audio intentions, version/provenance) and translate supported edits into native projects in an external editor such as DaVinci Resolve or Premiere Pro. Test real editing/round-trip capability; no MP4-only professional handoff. Keep simple previews and safe review changes in Content OS.

Creative research is a prerequisite to marketing-aware montage: extend the existing ResearchSignal -> Trend Engine -> Strategy Engine pipeline to provide an evidence-linked, platform/audience/goal-specific editorial treatment (hook, scene pacing, caption conventions, transitions, B-roll/audio). Own performance and Brand Brain override blindly copied public trends. Reuse existing orchestration and analytics; no second trend engine.

### M5 — Research-guided narrative AI rough cut

Goal: an editable, evidence-guided rough cut that tells a coherent story and preserves facts, with optional professional editing handoff. Research/Strategy supplies the editorial treatment; source-timecoded scene analysis supplies the actual usable footage. No assumed ability to predict viral performance or conversions.

Possible operations:
- transcription/alignment;
- silence removal;
- bad-take/duplicate detection;
- scene ordering;
- pacing;
- B-roll insertion;
- captions;
- line-break optimization;
- music and ducking;
- beat-aware cuts where useful;
- punch-ins;
- basic transitions;
- BrandKit lower thirds / CTA / end card.

Quality and Review remain explicit gates.

### M6 — Funnel Graph / campaign objective engine

Goal: model real customer journeys instead of treating every campaign as generic engagement.

Possible funnel events:
- impression;
- video view;
- engagement;
- profile visit;
- site/landing-page view;
- product view;
- lead;
- booked call;
- cart;
- purchase;
- repeat purchase;
- upsell/reactivation.

Metrics must be objective-aware:
- awareness;
- consideration;
- conversion;
- retention/expansion.

### M7 — Ads orchestration expansion

Goal: use Campaign + Funnel + Creative + performance memory to propose/run paid media under existing policy controls.

Future capabilities:
- campaign/ad-set structure;
- controlled creative/copy variants;
- audience recommendations;
- test budgets;
- experiment management;
- stop/downweight weak variants;
- scale winners within policy;
- hypothesis generation.

Existing OBSERVE / RECOMMEND / APPROVE / AUTOPILOT modes remain binding.

No unbounded spend authority.

### M8 — Marketing performance memory

Goal: make cross-campaign learning a core product advantage.

Persist and connect:
- objective;
- audience;
- funnel stage;
- research evidence;
- angle;
- hook;
- script;
- CTA;
- production source mix;
- creative/video features;
- organic metrics;
- paid metrics;
- conversions;
- revenue;
- human Review feedback.

Future recommendations must be confidence/sample-size aware.

### M9 — Web / Landing Page Studio

Goal: make web creation another Campaign output using the same Brand Brain.

Future output may include:
- hero;
- problem;
- solution;
- benefits;
- social proof;
- FAQ;
- CTA.

The page remains structured/editable and feeds conversion data back to Campaign learning.

### Separation requirement

Commercial Creative Studio, Video Studio and Private Creator Studio share Content OS Core but remain separate product modules.

Private Creator Studio:
- may reuse Campaign, Review, Library, Analytics, workers and Video Studio;
- retains creator-specific content tiers, generation and monetization policies;
- is not exposed as the default commercial SMM workflow.


## Cross-cutting compliance and policy-enforcement workstream

Priority: mandatory before unattended multi-client publishing. This workstream is not a replacement roadmap namespace; the three-class contract in `docs/PRODUCT_CONTRACT.md` is authoritative.

### Policy model and decision boundary

Implement three non-equivalent classes rather than one boolean `safe` field:
- LAW_SAFETY_HARD_BLOCK: no customer/admin/automation override;
- PLATFORM_POLICY_CONFIRMED_VIOLATION: Content OS performs no external publish/write and exposes no override that can force it;
- PLATFORM_POLICY_UNCERTAINTY_RISK: explicit acknowledgement may permit the exact version/Destination to proceed after warning and audit.

Brand and best-practice advisories remain separate from these compliance classes.

### Destination-aware compliance component

Input must include the exact final:
- media/assets;
- copy;
- metadata/hashtags/links/CTA;
- Destination, account and surface (organic, Ad, marketplace/listing, etc.).

Output must include classification/severity, detected rule, evidence/provenance/freshness, confidence, remediation, whether risk acknowledgement is permitted and user-facing warning text. The component remains separate from the creative generator and never infers permission from competitor behavior.

For uncertainty/risk only, Human Review or final pre-publish confirmation must show the consequence and compliant alternative, require an acknowledgement separate from creative approval, and persist actor, timestamp, exact content hash/version, Destination, warning version and policy evidence. Any relevant content edit or Destination change invalidates it.

No UI/API/admin/developer-mode path may bypass a law/safety block. High-risk ambiguous cases fail closed or enter dedicated review; contextual journalism, documentary or fiction is not rejected solely because violence/crime is depicted.

Immediately before publisher handoff, rerun compliance against the final persisted assets, copy, metadata and Destination. Persist the content version/hash, profile, Destination/account, classification, severity, policy/source, policy date/version/freshness, confidence, remediation, decision/actor/acknowledgement, request/session ID, timestamps, publish attempt/result and provider response.

Required regression coverage:
- a confirmed Otodom overlay violation is blocked from external write even if competitors use it;
- the clean asset with messaging in a permitted field passes that rule;
- confirmed platform-policy violations cannot be overridden into a Content OS write;
- uncertainty acknowledgement applies only to the exact version and Destination;
- content edits and Destination changes invalidate acknowledgement;
- confirmed Ads policy violations are never submitted;
- law/safety override attempts fail at API and UI boundaries;
- stale/unknown high-impact policy evidence yields NEEDS_COMPLIANCE_REVIEW and no unattended publication.


## Precision Image Editing workstream

Priority: required before Content OS claims reliable autonomous asset editing for professional/client workflows. This is a separate asset-level module/production line; it does not alter the fixed modelka STILL workflow, the current ComfyUI contract or Commercial Creative Studio's deterministic layout/typography/BrandKit/CTA responsibility.

1. Add a module-scoped Image Task Router for GENERATIVE_CREATE / LOCAL_EDIT / PRECISION_COMPOSITE. Unconstrained creation routes to an appropriate existing generation line rather than changing it.
2. Persist immutable source assets and a new Asset/AssetRevision for every edit, including parent asset, instruction, masks/references, workflow/tool/version, provenance and QA result.
3. Add mask-based LOCAL_EDIT with manual masking and optional evaluated segmentation candidates.
4. Evaluate structural controls and reference conditioning where appropriate; named models/tools remain candidates until approved and license-checked.
5. Add outside-mask preservation QA using pixel/perceptual/structural checks and reject protected-region drift.
6. Support inpainting, replacement/removal, background replacement, relighting, cleanup, outpainting/extension and controlled local edits.
7. For spatial work, ingest plans/maps/CAD or other spatial authority, register the source camera/scene and build deterministic geometry/composites before generative refinement.
8. Treat floor count, footprint, rotation, roads, parking, entrances and equivalent requirements as hard data-driven constraints.
9. Add pre-Review before/after, mask, drift, constraint and conceptual-vs-registered reporting.
10. Add regression cases R1-R6 from `docs/PRECISION_IMAGE_EDITING.md`.

Acceptance rule: an image that looks better but violates a protected region or hard spatial constraint is a failure, not a candidate.


## ContentItem distribution, reuse and workload workstream

Priority: required before multi-profile planning is production-ready for agencies, creators or multi-brand teams. This workstream extends M0 Campaign Core and M1 Production Planner without replacing the M0-M9 roadmap.

### Canonical relations and metrics

Plan the future domain around:
- the canonical M0 hierarchy, with PublicationVariant referencing ContentItem and Destination;
- ProfileRelationship/permission edges scoped to one Workspace;
- Asset/production execution and artifact lineage supporting ContentItem creation without becoming a parent hierarchy;
- optional ProductionSession/shoot/generation-batch history.

A PublicationVariant references one ContentItem and one Destination. Required metrics include unique ContentItems, total publications/PublicationVariants, production execution/session count, reused publications, reuse rate, estimated production effort and workload saved.

### Reuse permissions and planner

Profiles remain isolated by default. Reuse is same-Workspace only, opt-in and authorized by explicit profile relationships/permissions. No cross-workspace reuse is allowed for now. Allowed edges may share assets, references, approved ContentItems or permitted derivatives, but never automatically merge analytics, publishing permissions, ProviderConnections/accounts, profile Brand Brain, or profile policy/settings.

Relationship configuration may store NONE / WEAK / PARTIAL / STRONG overlap, audience/campaign fit, allowed and blocked topics, permitted reuse modes and native-collaboration permission. Shared ownership alone is insufficient.

For every editorial need, inspect permitted assets/references and compatible approved ContentItems first; score audience, objective, brand, format, timing, policy and permission fit; then choose NATIVE_COLLAB, SAME_ASSET_SAME_MESSAGE, SAME_ASSET_VARIANT_COPY, DERIVATIVE_EDIT or SEPARATE_PRODUCTION. Explain the rationale and incremental effort.

### Workload, Review, Calendar and Analytics

Add configurable production capacity per operator/team and planning horizon. The workload model may cover static/carousel work, reels from existing footage, shoots, complex edits, generated-media jobs, derivative cuts and copy-only variants. When capacity is exceeded, show overload, rank consolidation opportunities and recommend reuse/batching; only reduce low-priority slots when the user explicitly allows replanning, and never silently remove approved content.

Calendar and Review group PublicationVariants by ContentItem, show linked Destinations/collaboration modes and allow one Destination to be rejected without rejecting the canonical ContentItem. Material canonical-media changes invalidate dependent approvals as appropriate.

Maintain Destination capability flags for native collaboration, cross-post support, media/caption constraints, aspect ratio/duration and policy requirements. Persist analytics per PublicationVariant/Destination while retaining ContentItem and Campaign context; never merge profile analytics through reuse.

Required regression coverage:
- unrelated or unpermissioned profiles receive no reuse suggestion;
- cross-workspace reuse is rejected;
- strong-overlap same-Workspace profiles surface reuse before new production;
- B2B/B2C source footage can be reusable while incompatible copy remains separate;
- a native collaboration has one ContentItem and two PublicationVariants;
- same media with different CTA/copy creates Destination-specific variants;
- disabling a relationship prevents future reuse while preserving historical lineage;
- overloaded approved plans expose consolidation opportunities without silent rewrites;
- workload summaries separate ContentItems/publications from production effort.

The Metrohouse / Panorama Mickiewicza / Aurivon case remains a reference fixture for selective audience-aware reuse and operator capacity, not a hard-coded business rule.

### Slice F implemented foundation (Rolling Autonomy)

`MULTI_PROFILE_ORCHESTRATION_V1.md` records profile-owned execution grouped through existing
ContentSessions, deterministic total-count allocation, explicit directional relationships,
bounded calendar constraints and persisted reuse/workload evidence. It does not implement
PublicationVariant/Destination expansion, production-reuse materialization, native provider
collaboration or Slice G UI. Those remain future acceptance/dependencies, not implicit rights.
