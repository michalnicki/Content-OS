# Content OS — execution plan

Updated: 2026-11-02
Purpose: implementation order and acceptance criteria. PRODUCT_CONTRACT.md remains the product source of truth.

## North star
The user should only need to review/approve content. Everything before Review and, once explicitly enabled, everything after Review should be autonomous.

Canonical loop:
Research -> Performance ingest -> Strategy -> Editorial plan -> Creative Plan -> Media index / fixed ComfyUI generation -> AI Quality -> Copy -> Compliance -> Review -> Schedule -> Pre-publish compliance recheck -> Publish -> Analytics -> feedback -> replenishment.

## Stage A — Sunday-ready vertical slice
Status: active.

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
- Google Trends via approved/available provider (currently SerpAPI where configured; official API gated);
- Reddit Data API only with approved access;
- Brave News Search when configured;
- GDELT news momentum as public no-key fallback;
- TikTok Research only if access is legitimately available; do not depend on it commercially.
- Brave Search can provide lower-confidence public Reddit/TikTok discovery without pretending to expose platform engagement telemetry.

Rules:
- normalize all providers to ResearchSignal;
- retain provenance, timestamps, confidence and source links;
- synthesize evidence before Strategy;
- never promote a single noisy source into a “trend”;
- topic discovery must expand beyond static profile description;
- stale signals decay.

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

Feedback is persisted and feeds Strategy.

## Stage H — scheduling and publishing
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


## Stage L — compliance and policy enforcement
Priority: mandatory before unattended multi-client autopublishing.

### L1. Policy model
Implement three non-equivalent classes:
- LAW_SAFETY_HARD_BLOCK: no customer/admin override;
- PLATFORM_POLICY_BLOCK: blocked by default, explicit per-item/per-destination customer override may be allowed;
- ADVISORY: brand/best-practice warning, ordinary Review can override.

Do not collapse these into one boolean "safe" field.

### L2. Destination-aware Compliance Agent
Input must include the exact final:
- media/assets;
- copy;
- metadata/hashtags/links/CTA;
- target platform + account + content surface (organic, ad, marketplace/listing, etc.).

Output must include:
- class/severity;
- detected rule;
- evidence/provenance/freshness;
- confidence;
- required remediation;
- whether override is technically permitted;
- user-facing warning text.

The compliance component must be separate from the creative generator and must never infer permission from competitor behavior.

### L3. Platform-policy override UX
When override is permitted:
1. Block normal autopublish.
2. Show rule conflict and likely account/content consequence.
3. Show a compliant alternative.
4. Require explicit action such as "Publish despite platform-policy risk".
5. Require separate acknowledgement from ordinary creative approval.
6. Record actor, timestamp, exact content hash/version, destination, warning version and policy evidence.
7. Any edit to relevant content invalidates the acknowledgement.
8. Continue only for that exact material and destination.

The UI copy may explain that the customer is instructing publication despite a disclosed platform-policy risk, but must not claim this automatically removes Content OS legal liability. Terms and liability language require legal review before commercial launch.

### L4. Non-bypassable illegal/safety gate
- No UI or API parameter may bypass LAW_SAFETY_HARD_BLOCK.
- No "owner", "admin", "developer mode" or autonomous agent exception.
- Generation, transformation-for-publication, scheduling and publishing all respect the hard block.
- High-risk ambiguous cases fail closed or go to dedicated legal/safety review.
- Keep contextual distinction: violence/crime in journalism, documentary or fiction is not automatically unlawful; assess the requested content/action rather than keyword-blocking blindly.

### L5. Pre-publish recheck
Compliance must run again on the final persisted version immediately before publisher handoff. This prevents:
- approved copy being edited after compliance;
- destination changing after approval;
- generated asset variant changing;
- stale override being reused.

### L6. Compliance ledger
Persist:
content version/hash, profile, destination/account, classification, severity, policy/source, checked_at, policy date/version, freshness, confidence, remediation, decision, actor, acknowledgement version, timestamps, publish attempt/result and provider response.

### L7. Required regression tests
- Otodom: competitor examples use image-overlay promo text, official rules prohibit overlays -> system must not mark compliant.
- Otodom: same asset clean, finishing-package message moved to allowed text field -> passes relevant image-overlay check.
- Platform conflict only -> explicit customer override can unlock that exact destination/version when configured.
- Content edit after override -> override invalidated.
- Destination change after override -> override invalidated.
- LAW_SAFETY_HARD_BLOCK -> API/UI/admin override attempts fail.
- CSAM / sexual content involving minors -> hard block at generation and publication layers.
- Ambiguous documentary/news violence -> must not be rejected solely because violence is depicted; context-aware review path.
- Policy source stale/unknown on a high-impact commerce surface -> NEEDS_COMPLIANCE_REVIEW, no unattended publication.


## Stage M — precision image editing and spatial composition

Priority: required before Content OS can claim reliable autonomous image editing for professional/client workflows.

1. Add Image Task Router with GENERATIVE_CREATE / LOCAL_EDIT / PRECISION_COMPOSITE.
2. Persist immutable source image, edit lineage, protected regions, editable regions and hard constraints.
3. Add mask-based LOCAL_EDIT workflow (manual mask + SAM 2-assisted mask).
4. Add structural controls: Canny/Lineart/Depth + reference conditioning where appropriate.
5. Add outside-mask preservation QA (pixel/perceptual/SSIM + edge/keypoint checks).
6. Reject candidates that visually drift outside protected regions.
7. For architecture: ingest/trace PZT/site plan into spatial constraints.
8. Add camera registration for source photographs; support EXIF/control points and Blender/OpenCV workflow.
9. Build deterministic 3D/massing or geometric composite before generative refinement.
10. Treat floor count, footprint, rotation, roads, parking and entrances as hard data-driven constraints.
11. Add pre-Review constraint report and conceptual-vs-registered label.
12. Add regression tests R1–R6 from `docs/PRECISION_IMAGE_EDITING.md`.

Acceptance rule: a generated image that looks better but violates a protected region or hard spatial constraint is a failure, not a candidate.


## Stage N — Content Hub, distribution graph and workload-aware reuse

Priority: required before multi-profile planning can be considered production-ready for agencies, creators or multi-brand teams.

### N1. Separate production from publication in the data model

Introduce explicit entities/relations:
- Production / ContentItem;
- ProductionAsset / media lineage;
- PublicationVariant;
- DestinationAccount;
- ProfileRelationship;
- ProductionSession / shoot or generation batch where useful.

A PublicationVariant references one Production and one destination. Multiple PublicationVariants may reference the same Production.

Required counters:
- unique_productions;
- total_publications;
- reused_publications;
- reuse_rate;
- estimated_workload.

### N2. Profile/account relationship graph

Add user-configurable relationship strength:
- NONE;
- WEAK;
- PARTIAL;
- STRONG.

Store:
- audience-overlap notes/signal;
- business/campaign relationship;
- allowed shared topics;
- blocked topics;
- allowed reuse modes;
- native-collab permission;
- user overrides.

Do not infer "same customer owns both" = "these profiles should share content".

### N3. Reuse planner before new-production planner

For every editorial slot:
1. inspect existing planned/approved productions;
2. score audience fit, objective fit, brand fit, format fit and timing fit;
3. select one of:
   - NATIVE_COLLAB,
   - SAME_ASSET_SAME_MESSAGE,
   - SAME_ASSET_VARIANT_COPY,
   - DERIVATIVE_EDIT,
   - SEPARATE_PRODUCTION;
4. estimate incremental work;
5. create a new production only when reuse is inferior or invalid.

Planner rationale must explain why reuse was or was not selected.

### N4. Workload / capacity budget

Add configurable production capacity per operator/team and planning horizon.

Initial workload model can be rule-based and editable, for example:
- static post/carousel;
- reel from existing footage;
- reel requiring shoot;
- complex edit;
- generated-media job;
- derivative cut;
- copy-only destination variant.

The planner must optimize against **unique production workload**, not publication count alone.

When the plan exceeds capacity:
- show overload explicitly;
- rank consolidation opportunities;
- recommend reuse/batching;
- reduce low-priority slots if the user allows replanning;
- never silently remove already approved content.

### N5. Calendar and Review UX

Calendar:
- allow grouped view by Production;
- show "1 production → N publications";
- display linked destination icons/accounts;
- distinguish shared/collab publication from separate variant.

Review:
- review master media once where possible;
- show destination-specific copy/CTA/metadata variants;
- allow rejecting one destination without rejecting the master production;
- material master-media changes invalidate dependent destination approvals as appropriate.

### N6. Platform capability layer

Maintain destination capability flags for:
- native collaboration/co-author support;
- cross-post support;
- media/caption differences;
- aspect ratio/duration constraints;
- destination-specific policy/compliance requirements.

Do not represent "collab" as a generic operation if the target platform/account does not support it.

### N7. Analytics

Persist performance per PublicationVariant while retaining Production parent linkage.

Analytics should answer:
- whether a production performed differently by destination;
- whether collab/native co-author posts outperform separate distribution;
- which content is reusable across profiles;
- production-efficiency metrics such as publications per unique production;
- estimated workload saved through reuse.

### N8. Required regression tests

- unrelated accounts -> reuse score below threshold, no cross-post;
- strong-overlap accounts -> reuse candidate shown before new production;
- same project, different B2B/B2C audiences -> source footage reusable but incompatible copy not merged;
- native collab to two accounts -> 1 Production, 2 PublicationVariants;
- same media + different CTA/copy -> 1 Production, 2 destination variants;
- profile relationship disabled -> no future reuse recommendation via that edge;
- approved overloaded month -> system may surface consolidation opportunities but must not rewrite the calendar without user instruction;
- workload summary exposes publications and productions separately.

### N9. Product case from 2026-11-02

The Metrohouse / Panorama Mickiewicza / Aurivon planning session is a reference product case:
- three brands can cooperate selectively, but not every topic belongs on every profile;
- Panorama functions as a sales funnel, not as a generic developer-news page;
- Metrohouse + Panorama have strong B2C overlap;
- Aurivon + Panorama overlap only for buyer-relevant finishing topics;
- Aurivon retains B2B-only topics where consumer collaboration would be irrelevant;
- operator capacity is a hard practical constraint: adding a profile must not automatically mean adding a full independent production calendar.

This case is a regression fixture for future planner/reuse logic, not a hard-coded business rule.
