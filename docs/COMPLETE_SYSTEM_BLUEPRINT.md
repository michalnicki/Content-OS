# Content OS — Complete System Blueprint

Updated: 2026-11-02
Status: strategic product blueprint
Purpose: define the complete target system so individual Waves build toward one coherent product rather than isolated features.

## North Star

Content OS is not a social scheduler and not an AI video generator.

The target product is an AI-native operating system for the full content and social marketing lifecycle:

Research
-> Strategy
-> Campaign
-> Creative Intelligence
-> Content Planning
-> Asset / Generation
-> AI QA
-> Human Review
-> Scheduling
-> Publishing
-> Community
-> Analytics / Attribution
-> Ads
-> Learning
-> Replenishment

The system must be capable of running this loop repeatedly for multiple profiles, brands, clients and workspaces.

Generation is only one layer. The moat is the decision system that knows what to create, why, for whom, which production path to use, when to publish, what happened afterwards and what to change next.

---

# 1. Competitive benchmark: what the market proves is valuable

This blueprint uses current products as evidence of useful product patterns, not as a requirement to clone them.

## HeyGen
Strongest lessons:
- Video Agent: one brief -> script -> scenes -> visuals -> voice -> captions -> render.
- Digital twins / talking avatars.
- Translation, dubbing and lip sync.
- Batch/API generation.

Content OS direction:
- Do not rebuild a proprietary avatar stack as a core priority.
- Treat avatar/video services as providers.
- Build a stronger orchestration layer around Campaign, Research, Brand and performance history.

## Arcads
Strongest lessons:
- Agent picks the appropriate image/video tools.
- UGC ad production and recurring characters.
- Model-agnostic creative generation.
- Brand memory.
- Competitor/creative research.
- Workflows and scheduled routines.
- Analyze winning Meta creatives and generate variants.

Content OS direction:
- GenerationRouter / ProviderRouter is mandatory.
- Brand Memory is a first-class domain.
- Creative Intelligence must connect research directly to briefs and variants.
- Scheduled agents should operate on real workspace data with guardrails.

## Creatify
Strongest lessons:
- URL/product -> ad.
- Ad Agent with iterative chat-based editing.
- Creative insights: hooks, CTA, angles, pacing, competitor patterns.
- Generate variants for testing.

Content OS direction:
- Product / landing-page ingestion should be a reusable source type.
- Campaign creation should be able to start from URL, product or brief.
- Revision should work conversationally while preserving version history.

## Runway and model hubs
Strongest lesson:
- Model quality and availability change too quickly to couple product UX to one model.

Content OS direction:
- Stable internal generation contracts.
- Dynamic model/provider routing.
- Cost, quality, latency and capability based selection.

## ElevenLabs
Strongest lessons:
- Voice cloning / TTS.
- Transcription.
- Dubbing and localization.
- Music and sound effects.
- API-first audio workflows.

Content OS direction:
- Audio should be a provider-neutral subsystem rather than buried inside Video Studio.
- Localization variants belong to the content graph.

## OpusClip
Strongest lessons:
- Long-form -> short-form autonomous repurposing.
- Multimodal curation.
- Virality scoring.
- Auto reframe.
- Captions and B-roll.
- Brand templates.
- Direct distribution.

Content OS direction:
- Add Repurposing Pipeline as a dedicated production path.
- Reuse Quality AI + performance history instead of a generic virality score alone.
- Long-form assets should be able to spawn many derived content items.

## Vista Social
Strongest lessons:
- Unified inbox for comments, DMs, mentions and reviews.
- Automations driven by keyword or intent.
- CRM-like contact context.
- Social listening.
- Trends.
- Tasks, assignments and approval workflow.
- AI assistant that understands real social/account data and can act on it.
- Scheduled AI agents.

Content OS direction:
- Community Inbox must eventually be a first-class module.
- Contact / audience interaction memory should be separated from content objects.
- Agent actions must run through the same permissions, audit and approval system as UI actions.

## Ocoya
Strongest lessons:
- One prompt -> multi-post campaign.
- Brand identity applied automatically.
- Calendar filled automatically.
- AI assistant can control the product through API/MCP.

Content OS direction:
- Campaign creation should support an autonomous plan-to-calendar flow.
- The internal service layer should later expose agent-safe tools / MCP.
- UI and agents must operate the same underlying commands.

## Sprinklr / Brandwatch / Hootsuite class
Strongest lessons:
- Social listening and consumer intelligence.
- Governance and approvals.
- Enterprise-scale roles / permissions.
- Centralized analytics and reporting.
- Inbox / customer care.
- Competitor intelligence.
- Compliance and audit.

Content OS direction:
- Governance is not an afterthought.
- Listening, permissions, audit and data provenance become important for commercial teams/agencies.

## Metricool
Strongest lessons:
- Organic and paid analytics in one place.
- Cross-platform normalization.
- Competitor performance comparisons.

Content OS direction:
- Organic + paid + business outcome metrics must share one reporting layer.
- Preserve platform-native metrics and normalized metrics separately.

## Predis.ai
Strongest lessons:
- Generate complete posts, not disconnected copy/assets.
- Brand kits.
- Competitor analysis.
- Scheduling + approvals.
- Ad variants.

Content OS direction:
- ContentPackage should become a useful logical aggregate:
  creative + copy + platforms + variants + schedule + QA + provenance.

## Foreplay / Motion creative intelligence
Strongest lessons:
- Swipe file / reference library.
- Competitor ad monitoring.
- Hook / angle / offer decomposition.
- Creative analytics connected to production briefs.
- Winning-pattern analysis.

Content OS direction:
- Expand current Reference Library into Creative Intelligence.
- Competitor evidence should be structured, searchable and linkable to CampaignStrategy.
- A brief should contain provenance: why this hook/angle/format was chosen.

## Modash / creator platforms
Strongest lessons:
- Creator discovery.
- Relationship CRM.
- Campaign deliverables.
- Attribution / ROI.
- Reuse top creators and find lookalikes.

Content OS direction:
- Influencer/Creator module is a later expansion, not core Wave 2.
- Architecture should allow external creators / collaborators to become campaign resources.

---

# 2. Complete target product map

## A. Workspace, users and commercial tenancy

Core objects:
- User
- Workspace
- WorkspaceMember
- Role / permissions
- Profile
- Client / brand grouping where needed
- Plan / entitlement
- AuditEvent

Required capabilities:
- multi-workspace;
- agency/client separation;
- role-based actions;
- client reviewer access;
- audit history;
- feature entitlements;
- usage limits;
- data export / deletion.

Commercial onboarding:
1. create workspace;
2. add brand/profile;
3. add Brand Brain;
4. connect accounts;
5. connect media source or worker;
6. choose autonomy level;
7. run readiness check;
8. enter Command Center.

---

## B. Brand Brain / Brand Memory

New first-class domain.

Suggested objects:
- BrandProfile
- BrandVoice
- BrandVisualSystem
- BrandVocabulary
- BrandRule
- BrandAudience
- BrandProduct
- BrandAsset
- BrandReference

Store:
- logo variants;
- fonts;
- colors;
- tone;
- preferred vocabulary;
- banned claims/phrases;
- CTA rules;
- audience definitions;
- products/services;
- offer data;
- positioning;
- differentiators;
- visual references;
- subtitle styles;
- pacing preferences;
- music/audio preferences;
- legal/compliance notes.

Inheritance:
Workspace defaults
-> Brand
-> Profile
-> Campaign overrides
-> Content item overrides

Important:
Do not copy brand instructions into every prompt manually.
Agents should receive a compiled effective brand context.

---

## C. Research & Intelligence

Current ResearchSignal should evolve into a broader evidence system.

Sources:
- Google Trends;
- platform trends;
- public social signals;
- competitor posts;
- competitor ads;
- news;
- search;
- creator/influencer signals;
- own performance;
- paid performance;
- business events.

Suggested capabilities:
- topic discovery;
- trend velocity;
- trend decay;
- audience relevance;
- competitor watchlists;
- content gap detection;
- hook / angle / offer extraction;
- recurring intelligence refresh;
- evidence confidence;
- source provenance.

Output:
Research evidence should feed Strategy, not directly generate random posts.

---

## D. Social Listening

Separate from generic trend research.

Track:
- brand mentions;
- product mentions;
- campaign hashtags;
- competitors;
- category terms;
- sentiment;
- frequently asked questions;
- emerging complaints;
- purchase intent;
- creator mentions.

Outputs:
- alerts;
- content opportunities;
- support/community tasks;
- reputation risks;
- research signals.

Later:
visual/logo recognition and broader web listening may be delegated to external providers.

---

## E. Campaign & Strategy

Campaign remains the core business/workflow container.

Campaign should eventually contain:
- objective;
- audiences;
- offer;
- target platforms;
- KPI targets;
- research evidence;
- strategy;
- content pillars;
- experiments;
- creative angles;
- references;
- production coverage;
- organic results;
- paid results;
- business outcomes;
- learnings.

CampaignStrategy needs version history:
- what changed;
- why;
- evidence used;
- expected effect;
- result.

---

## F. Creative Intelligence

Expand current ReferenceItem concept.

Suggested objects:
- CreativeReference
- CompetitorCreative
- CreativePattern
- HookPattern
- OfferPattern
- CTA Pattern
- VisualPattern
- CreativeInsight
- SwipeBoard

Capabilities:
- save references;
- ingest competitor ads;
- transcribe/analyze video;
- extract hooks, structure, scenes, CTA, offer, pacing;
- semantic search;
- visual similarity search;
- compare own winners vs market patterns;
- attach evidence to CreativeBrief;
- find repeated winning patterns;
- detect saturation / overused concepts.

This is a major future differentiator.

---

## G. Editorial planning

Planner should operate at several levels:
- always-on profile plan;
- campaign plan;
- event/holiday plan;
- reactive/trend plan;
- repurposing plan;
- paid creative testing plan.

Inputs:
Strategy + Research + available assets + production capacity + performance + calendar gaps.

Outputs:
EditorialSlot / ContentIntent.

Planner must understand:
- frequency caps;
- platform mix;
- format mix;
- quality vs spam tradeoff;
- audience timezone;
- production cost;
- available inventory;
- campaign deadlines.

---

## H. Media Library / DAM / Media Intelligence

Current Asset library remains foundational.

Target capabilities:
- local / Drive / cloud / generated sources;
- dedupe;
- fingerprints;
- embeddings;
- face/person/subject clustering where appropriate;
- quality score;
- blur/exposure/composition detection;
- semantic tags;
- transcript;
- scene detection;
- licensing/rights metadata;
- campaign usage history;
- performance history;
- archive state;
- reference vs publishable media distinction;
- derivative relationships.

AI Culling:
- event/session grouping;
- top shots;
- near-duplicate selection;
- diversity selection;
- reasons for rejection.

---

# 3. Production system

## I. GenerationProvider abstraction

Mandatory before deep Video Studio expansion.

Provider types may include:
- local_comfy;
- local_video_worker;
- heygen;
- runway;
- external model hub;
- image provider;
- audio provider.

Do not expose providers as the primary product model.

Internal jobs should request capabilities, for example:
- image_generation;
- image_edit;
- image_to_video;
- text_to_video;
- talking_avatar;
- performance_transfer;
- lip_sync;
- voice;
- dubbing;
- music;
- upscaling.

GenerationRouter chooses provider/model based on:
- required capability;
- quality;
- consistency;
- reference support;
- duration;
- resolution;
- latency;
- cost;
- privacy;
- local hardware availability;
- policy;
- commercial plan.

Track per job:
- provider;
- model;
- settings;
- estimated cost;
- real cost;
- latency;
- failure reason;
- output QA.

This prevents model/vendor lock-in.

---

## J. Image Studio

Target capabilities:
- text-to-image;
- reference-to-image;
- product placement;
- background replacement;
- inpainting/edit;
- style/reference transfer;
- recurring character consistency;
- aspect ratio variants;
- batch generation;
- transparent assets;
- ad/static variants.

For modelka:
local Comfy remains a strategic primary path because consistency and cost control matter.

---

## K. Video Studio

This is a major target module.

### Video Agent workflow

Input may be:
- Campaign;
- ContentIntent;
- product URL;
- script;
- existing asset;
- reference creative;
- simple natural-language brief.

Pipeline:
1. VideoBrief
2. ScriptPlan
3. ScenePlan
4. ShotPlan
5. provider/model routing per scene
6. source asset selection/generation
7. voice/audio
8. assembly
9. captions/graphics
10. QA
11. human Review
12. platform variants
13. publish
14. performance feedback

Suggested objects:
- VideoProject
- VideoBrief
- ScriptVersion
- ScenePlan
- Shot
- RenderJob
- TimelineVersion
- AudioTrack
- CaptionTrack
- VideoVariant

### ScenePlan should contain
- purpose;
- duration;
- visual description;
- A-roll/B-roll;
- speaker/character;
- dialogue/VO;
- camera;
- motion;
- reference assets;
- on-screen text;
- transition;
- music/SFX intent;
- generation capability required.

### Required production modes
- prompt -> video;
- image -> video;
- reference/performance transfer;
- talking avatar;
- UGC ad;
- product ad;
- B-roll;
- existing footage edit;
- long-form repurpose;
- localization/dubbing;
- mixed generated + real footage.

### Human control
Agent may propose the whole project, but user must be able to:
- regenerate a scene;
- change actor/model/provider;
- edit script;
- replace B-roll;
- adjust timing;
- request conversational changes;
- preserve previous versions.

Do not force full re-render for a local change when provider supports partial regeneration.

---

## L. Repurposing Pipeline

Dedicated workflow inspired by long-to-short products.

Inputs:
- podcast;
- interview;
- long video;
- livestream;
- event;
- webinar;
- raw shoot.

Steps:
- transcript;
- chapters/scenes;
- highlight extraction;
- clip scoring;
- platform intent;
- auto reframe;
- silence/filler cleanup;
- captions;
- optional B-roll;
- copy;
- Review;
- schedule.

Derived clips should retain lineage to the source asset.

Use actual historical profile performance when scoring candidate clips.

---

## M. Audio & Localization

Separate provider-neutral subsystem.

Capabilities:
- speech-to-text;
- diarization;
- TTS;
- approved voice clone;
- voice isolation / cleanup;
- translation;
- dubbing;
- lip sync;
- music;
- sound effects.

Suggested objects:
- VoiceProfile
- Transcript
- TranslationVariant
- AudioGeneration
- DubbingProject

Localization should create Platform/Language variants linked to one parent Content item.

---

# 4. Review, collaboration and workflow

## N. Review

Review remains a core differentiator.

Review queue types should include:
- content idea;
- strategy change;
- image;
- video;
- script;
- copy;
- schedule;
- ad recommendation;
- campaign action;
- automated inbox reply for sensitive cases.

Actions:
- Approve
- Reject
- Edit
- More Like This
- Regenerate
- Comment
- Assign
- Request changes

Support:
- internal comments;
- client approval;
- versions;
- reasons/feedback;
- bulk approval where safe.

Review feedback should feed future planning/generation.

---

## O. Tasks and production workflow

Commercial/agency use eventually needs:
- assignee;
- due date;
- task status;
- comments;
- attachments;
- custom fields;
- production checklist;
- dependencies.

Do not turn Content OS into generic project management.
Tasks exist only to support content/campaign workflow.

---

# 5. Distribution and community

## P. Calendar

Target:
- month/week/day;
- drag/drop;
- campaigns and always-on content together;
- status visualization;
- platform variants;
- production readiness;
- gaps;
- conflicts;
- capacity warnings;
- timezone-aware display;
- best-time recommendations;
- reschedule with policy checks.

---

## Q. Publishing

Provider-neutral PublicationAdapter.

Capabilities:
- draft;
- schedule;
- publish;
- retry;
- reconcile unknown state;
- media validation;
- per-platform requirements;
- first comment/metadata where supported;
- platform-specific copy;
- thumbnails/covers;
- alt text;
- localization variants.

Do not treat one content item as one identical payload for every platform.

Long-term object:
PublicationVariant / PlatformVariant.

---

## R. Unified Inbox / Community

New future module.

Ingest where provider APIs allow:
- comments;
- DMs;
- mentions;
- reviews;
- ad comments;
- collaboration invitations.

Features:
- unified conversation view;
- unread/priority;
- sentiment;
- intent classification;
- tags;
- assignment;
- internal notes;
- saved replies;
- AI suggested replies;
- approved automations;
- spam/risk flags.

Automations:
trigger:
- keyword;
- intent;
- sentiment;
- source;
- campaign;
- follower/customer status;
- time window.

actions:
- reply;
- DM;
- tag;
- assign;
- create lead/task;
- notify human.

Sensitive replies should remain review-gated.

---

## S. Lightweight Social CRM

Do not build a generic CRM.

Maintain audience/contact context useful for social:
- handles/identities;
- interaction history;
- tags;
- lead status;
- campaign/source;
- consent-related metadata;
- notes;
- revenue/customer link when available.

This enables:
comment -> DM -> lead -> conversion feedback.

---

# 6. Analytics, attribution and learning

## T. Analytics

Three layers:

### 1. Platform-native metrics
Keep exact provider metrics.

### 2. Normalized cross-platform metrics
Examples:
- views;
- reach;
- watch time;
- engagement;
- saves;
- shares;
- follows;
- clicks.

### 3. Business outcomes
- leads;
- subscriptions;
- purchases;
- revenue;
- custom conversion events.

Views/reach definitions differ by platform, so normalized reporting must not destroy native context.

Views:
- profile;
- campaign;
- platform;
- format;
- content tier;
- creative angle;
- hook;
- asset;
- time period.

---

## U. Creative Analytics

Connect performance to creative structure.

Track attributes such as:
- hook;
- angle;
- offer;
- CTA;
- format;
- duration;
- first-frame type;
- visual style;
- actor/character;
- pacing;
- scene count;
- audio style;
- reference pattern.

Questions system should answer:
- which hooks are winning?
- which visual patterns are fatigued?
- which formats work for this profile?
- which references produced winners?
- which generated provider/model has the best quality/cost/performance?
- which creative traits correlate with paid/organic results?

This should feed Strategy and Creative Planner.

---

## V. Attribution

Existing BusinessEvent is the foundation.

Future levels:
- direct deterministic events;
- tracking links/codes;
- platform conversions;
- first-party pixel/server events;
- campaign attribution;
- assisted attribution where evidence supports it.

Never present inferred attribution as deterministic.

Store:
- attribution model;
- source evidence;
- confidence.

Later:
LTV and cohort value.

---

# 7. Paid media

## W. Ads Control Plane

Already founded.

Target:
- account discovery;
- campaign/ad group/ad management;
- creative association;
- organic-to-paid recommendation;
- creative testing;
- budget guardrails;
- read-only analysis;
- human approval;
- optional controlled autopilot;
- cross-platform paid analytics;
- creative fatigue detection.

Creative Intelligence should connect directly to Ads:
winner -> generate controlled variations -> Review -> test -> learn.

External writes stay OFF by default.

---

# 8. Creator / Influencer expansion

## X. Creator relationships

Later commercial module.

Capabilities:
- creator discovery adapter;
- shortlist;
- creator profile;
- audience fit;
- authenticity indicators;
- outreach;
- notes/status;
- campaign deliverables;
- content ingestion;
- cost;
- links/codes;
- performance;
- ROI.

Do not build a 300M-profile discovery database internally.
Use external providers where appropriate.

---

# 9. Agentic automation

## Y. Agent architecture

Agents should not directly mutate arbitrary DB state.

Use typed internal commands/tools:
- Research
- Plan campaign
- Create editorial slots
- Generate creative
- Send to Review
- Schedule
- Publish
- Analyze
- Replenish
- Inbox action
- Ads recommendation

Same command layer should serve:
- UI;
- internal agents;
- eventual MCP/API.

Every write should have:
- actor;
- workspace;
- permissions;
- policy decision;
- audit;
- idempotency where relevant.

---

## Z. Routines / scheduled agents

Examples:
- daily trend scan;
- weekly strategy learning;
- calendar replenishment;
- competitor ad watch;
- campaign health report;
- inbox sweep;
- failed publishing recovery;
- monthly client report;
- creative fatigue detection.

Agents should produce decisions/recommendations or safe bounded actions, not uncontrolled background mutation.

---

# 10. Experimentation

Add structured experiments instead of informal A/B notes.

Experiment:
- hypothesis;
- variable;
- control;
- variants;
- target metric;
- sample window;
- status;
- result;
- confidence;
- learning.

Examples:
- hook A vs B;
- 15s vs 30s;
- real footage vs generated;
- thumbnail;
- CTA;
- posting time;
- creator;
- paid creative.

Strategy should consume confirmed learnings.

---

# 11. Cost and capacity intelligence

Critical once multiple AI providers exist.

Track:
- API credits;
- generation cost;
- local GPU time;
- render duration;
- retries/failures;
- storage;
- paid API usage;
- cost per approved asset;
- cost per published content;
- cost per result where meaningful.

GenerationRouter can optimize:
quality / cost / latency.

Workspace policies may set:
- monthly AI budget;
- per-generation max cost;
- preferred local-first mode;
- allowed providers.

---

# 12. Integrations architecture

Connection model:
ProviderConnection
-> ExternalAccount / capability discovery
-> adapters

Categories:
- social;
- ads;
- storage;
- analytics;
- commerce;
- CRM;
- creative generation;
- voice/audio;
- influencer;
- notifications.

Customer should use OAuth/connect buttons where possible.

No normal SaaS customer should manage developer App Secrets.

---

# 13. Worker architecture

Cloud control plane:
- auth;
- tenancy;
- DB;
- campaign;
- planning;
- review;
- calendar;
- integrations;
- analytics;
- agent orchestration.

Workers:
- local Windows/RTX;
- optional cloud GPU;
- specialized external providers.

Worker capabilities should be discoverable:
- models/workflows;
- VRAM class;
- generation types;
- max resolution;
- online status.

Job routing must not assume user PC is always online.

---

# 14. Governance / safety / commercial readiness

Required before serious external customers:
- authentication;
- role permissions;
- audit;
- secure secret storage;
- OAuth lifecycle;
- disconnect/data deletion;
- tenant isolation;
- backup;
- error/retry visibility;
- usage accounting;
- rate limits;
- policy/approval gates;
- provider terms compliance;
- consent/rights metadata for cloned faces/voices where applicable.

For agencies:
- client reviewer role;
- workspace/profile access boundary;
- shareable reports;
- approval links later if safe.

---

# 15. Product surfaces

Target navigation:

1. Command Center
2. Campaigns
3. Review
4. Calendar
5. Library
6. Intelligence
7. Creative Studio
8. Video Studio
9. Community
10. Analytics
11. Ads
12. Creators
13. Automations
14. System

Not every module must be visible for every workspace.
Use feature entitlements and profile needs.

---

# 16. What Content OS should build vs integrate

## Build as core moat
- campaign/strategy brain;
- research evidence and feedback loop;
- editorial planning;
- Brand Brain;
- Media Intelligence;
- Review;
- calendar/publishing orchestration;
- normalized analytics;
- business event feedback;
- creative intelligence;
- generation routing;
- agent command layer;
- autonomy/replenishment;
- Ads decision/control plane.

## Build locally where strategically useful
- modelka image generation;
- fixed Comfy workflows;
- QA;
- selected image/video production;
- embedding/media analysis.

## Prefer provider integration first
- talking avatars/digital twins;
- premium dubbing/voice;
- state-of-the-art video generation models;
- broad social listening datasets;
- influencer discovery database;
- enterprise attribution sources.

This keeps the product complete without attempting to recreate every specialized AI lab/data vendor.

---

# 17. Roadmap impact

Current Wave 1 / Wave 2 direction should NOT be interrupted.

## Before Wave 3
Add formal Brand Brain domain to architecture/design work.

## Wave 3 Campaign Intelligence
Include:
- strategy evidence;
- creative angles;
- experiment definitions;
- brand context;
- competitor/creative evidence links.

## Before / inside Wave 4
Mandatory:
1. GenerationProvider abstraction.
2. GenerationRouter.
3. VideoBrief.
4. ScriptPlan.
5. ScenePlan / ShotPlan.
6. provider-independent RenderJob.
7. versioned creative outputs.
8. AudioProvider abstraction.
9. Repurposing pipeline contracts.
10. cost/latency/provider provenance.

## After core publishing/analytics stability
Add:
- Creative Intelligence ingestion;
- competitor monitoring;
- Unified Inbox;
- community automations;
- social listening.

## Later growth layer
- creator/influencer module;
- advanced attribution;
- LTV;
- commerce/CRM enrichment;
- external MCP/API ecosystem.

---

# 18. Definition of “complete”

Content OS is functionally complete when a brand can start with:

“Grow this account / launch this campaign / sell this product”

and the system can, with appropriate autonomy and human approvals:

1. understand the brand;
2. research market/audience/competitors;
3. propose strategy;
4. create campaign;
5. plan calendar;
6. source/select/generate assets;
7. produce images/videos/audio/copy;
8. create platform variants;
9. QA content;
10. route decisions to Review;
11. schedule/publish;
12. manage incoming engagement;
13. analyze organic + paid + business results;
14. recommend or perform bounded Ads actions;
15. learn what worked;
16. update strategy;
17. replenish the next content cycle.

No single competitor reviewed currently owns this entire loop with the same combination of:
- local/private production option;
- model/provider independence;
- human Review;
- organic + paid + business feedback;
- strategy learning;
- multi-profile automation.

That integrated loop is the target product.
