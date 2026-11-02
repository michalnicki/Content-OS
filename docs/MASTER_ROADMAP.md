# Content OS — Master Roadmap

Updated: 2026-11-02
Status: planning source of truth

## Purpose

This file converts the complete product blueprint into an executable sequence.
It exists to prevent feature overload and to keep development focused.

Rule:
Do not build everything at once.
Each phase should unlock the next one and preserve working behavior.

---

# Phase 0 — Foundation / stabilization

Status: in progress

Goal:
Create a backend foundation that can support the final product without forcing another rewrite.

Includes:
- Workspace / tenancy
- Campaign
- ProviderConnection
- Command Center aggregation
- migration safety
- tenant isolation
- audit
- compatibility with existing pipelines

Exit criteria:
- Wave 1 merged to dev
- migrations safe on existing DB
- tenant isolation verified
- Campaign foundation stable
- provider abstraction stable

---

# Phase 1 — Commercial connection framework

Goal:
Make Content OS capable of onboarding external users/accounts safely.

Includes:
- authenticated actor integration
- role enforcement
- secure token/secret storage
- OAuth state/callback lifecycle
- provider adapter contract
- connection wizard API
- fake provider in CI
- reconnect/revoke
- connection health/readiness
- external account discovery contracts

Important:
Do not implement every real provider yet.

Exit criteria:
- one complete fake OAuth path
- workspace/profile permissions enforced
- secure secret boundary
- UI-ready onboarding contract

---

# Phase 2 — Brand Brain

Goal:
Give all agents one reusable source of brand truth.

Core:
- BrandProfile
- BrandVoice
- BrandVisualSystem
- BrandVocabulary
- BrandAudience
- BrandProduct
- BrandRule
- BrandReference

Inheritance:
Workspace -> Brand/Profile -> Campaign -> Content override

Must support:
- colors/fonts/logos
- tone
- CTA rules
- banned phrases
- positioning
- audiences
- offers/products
- visual references
- subtitle/video style
- compliance notes

Exit criteria:
- effective brand context can be compiled for any Profile/Campaign
- agents no longer manually duplicate brand instructions

---

# Phase 3 — Campaign Intelligence

Goal:
Turn Campaign from a container into the strategic brain of the system.

Includes:
- CampaignStrategy
- objectives and KPI targets
- audiences
- offers
- research evidence
- creative angles
- content pillars
- experiment definitions
- strategy version history
- rationale/evidence
- campaign learning summary

Connect:
ResearchSignal + performance + BusinessEvent + Ads data

Exit criteria:
Campaign can explain:
- what it is trying to achieve
- why these content decisions exist
- what evidence supports them

---

# Phase 4 — Creative Intelligence

Goal:
Connect market/competitor evidence directly to creative production.

Includes:
- expanded Reference Library
- CreativeReference
- CompetitorCreative
- CreativePattern
- Hook/Angle/Offer/CTA patterns
- Swipe boards
- semantic search
- visual similarity
- structured creative analysis
- evidence attached to briefs

Later sources:
- Meta ad libraries
- competitor social
- saved references
- own winning content

Exit criteria:
CreativeBrief can cite actual evidence and winning patterns.

---

# Phase 5 — Production Control Plane

Goal:
Create one stable orchestration layer above all image/video/audio generators.

Mandatory abstractions:
- GenerationProvider
- GenerationRouter
- worker capabilities
- render/generation jobs
- cost/latency/provider provenance
- versioned outputs

Provider candidates:
- local Comfy
- local video worker
- cloud GPU
- HeyGen
- Runway
- other future providers

Routing criteria:
- capability
- quality
- cost
- latency
- privacy
- consistency
- available hardware

Exit criteria:
Business logic requests a capability, not a specific AI vendor/model.

---

# Phase 6 — Image Studio

Goal:
Productize existing still-image generation and editing.

Includes:
- text-to-image
- reference-to-image
- edit/inpaint
- recurring character
- product placement
- aspect variants
- batch generation
- QA
- TOP3
- Review
- lineage/provenance

Modelka:
- local Comfy remains primary strategic path

Exit criteria:
Cloud control plane can reliably orchestrate local image generation.

---

# Phase 7 — Video Studio

Goal:
Create the complete Video Agent workflow.

Pipeline:
VideoBrief
-> ScriptPlan
-> ScenePlan
-> ShotPlan
-> provider routing
-> source/generation
-> audio
-> timeline/assembly
-> captions/graphics
-> QA
-> Review
-> platform variants
-> publish
-> performance feedback

Production modes:
- prompt -> video
- image -> video
- talking avatar
- UGC ad
- product ad
- B-roll
- performance transfer
- mixed real/generated footage

Human controls:
- regenerate one scene
- edit script
- replace B-roll
- change actor/provider
- version history

Exit criteria:
A campaign brief can become a reviewable video project without manually operating each model.

---

# Phase 8 — Audio / Localization

Goal:
Make voice/audio/language provider-neutral.

Includes:
- STT
- diarization
- TTS
- voice profiles
- dubbing
- translation
- lip sync
- music/SFX

Exit criteria:
One content item can create language/audio variants without becoming separate unrelated content.

---

# Phase 9 — Repurposing Pipeline

Goal:
Long-form -> reusable short-form content.

Includes:
- transcript
- chapter/scene detection
- highlight extraction
- clip scoring
- reframe
- cleanup
- captions
- optional B-roll
- copy
- Review
- schedule

Exit criteria:
One long recording can automatically produce multiple review-ready short pieces with lineage.

---

# Phase 10 — Publishing V2

Goal:
Make distribution truly multi-platform.

Add:
- PublicationVariant / PlatformVariant
- platform-specific copy
- thumbnails/covers
- alt text
- first comment where supported
- per-platform media requirements
- retry/reconcile
- localization variants

Exit criteria:
One Content intent can safely create different native outputs per platform.

---

# Phase 11 — Analytics V2

Goal:
Unify organic, paid and business outcomes.

Layers:
1. native metrics
2. normalized metrics
3. business outcomes

Views:
- profile
- campaign
- platform
- format
- tier
- creative pattern
- asset
- date range

Creative analytics:
- hooks
- angles
- offers
- CTA
- duration
- first frame
- visual style
- provider/model

Exit criteria:
System can explain what is working and feed that back into Strategy.

---

# Phase 12 — Ads V2

Goal:
Close the loop from organic winner to paid experiment.

Includes:
- account discovery
- ad entities
- creative variants
- recommendations
- approval
- controlled writes
- budget guardrails
- creative fatigue
- paid/organic comparison

Exit criteria:
Winner -> controlled variation -> Review -> paid test -> learning.

---

# Phase 13 — Community / Inbox

Goal:
Extend Content OS beyond publishing into engagement.

Includes:
- comments
- DMs
- mentions
- reviews
- ad comments
- unified inbox
- sentiment
- intent
- assignment
- AI suggested replies
- safe automations
- lightweight social CRM

Exit criteria:
System can handle post-publication interaction, not only content creation.

---

# Phase 14 — Social Listening

Goal:
Detect market/audience signals outside owned posts.

Includes:
- brand mentions
- competitor mentions
- products
- categories
- hashtags
- sentiment
- FAQ themes
- complaints
- purchase intent

Exit criteria:
Signals can generate ResearchEvidence, alerts and content opportunities.

---

# Phase 15 — Creator / Influencer

Goal:
Support creator-led campaigns without building a discovery database internally.

Includes:
- external discovery providers
- shortlist
- creator CRM
- outreach
- deliverables
- cost
- attribution
- ROI
- reusable creator history

---

# Phase 16 — Agentic Automations

Goal:
Make the system continuously useful without uncontrolled autonomy.

Scheduled routines:
- trend scan
- competitor watch
- campaign health
- replenishment
- inbox sweep
- publishing recovery
- creative fatigue
- weekly learning
- monthly report

Rules:
- typed commands
- permissions
- audit
- bounded actions
- approvals where required

---

# Phase 17 — Commercial SaaS layer

Goal:
Make Content OS sellable at scale.

Includes:
- billing
- entitlements
- usage accounting
- AI budgets
- API quotas
- storage quotas
- client roles
- shareable reports
- backup/restore
- data export/deletion
- support/admin tooling

---

# What NOT to do now

Do not:
- build all provider integrations simultaneously
- build Digital Twin from scratch
- build a global influencer database
- build generic CRM/project management
- rebuild current working pipelines for elegance
- start UI-heavy work before contracts stabilize
- tie Video Studio to one vendor/model

---

# Development priority bands

## P0 — must exist for everything else
- Wave 1 foundation
- Wave 2 connections/security
- Brand Brain
- Campaign Intelligence
- GenerationProvider / Router

## P1 — core product value
- Creative Intelligence
- Image Studio
- Video Studio
- Review
- Publishing V2
- Analytics V2

## P2 — closes commercial marketing loop
- Ads V2
- Repurposing
- Audio/Localization
- Community Inbox
- Social Listening

## P3 — expansion
- Creator/Influencer
- advanced attribution/LTV
- commerce/CRM enrichments
- broad external API/MCP ecosystem

---

# Practical rule for every Codex task

Every substantial task should answer:

1. Which phase does this belong to?
2. What existing contract does it extend?
3. What does it unlock?
4. What is explicitly out of scope?
5. How is tenant isolation preserved?
6. What are the migration implications?
7. What tests prove it works?
8. Does it introduce vendor/model lock-in?
9. Does it affect UI contracts?
10. Is this necessary now or only architecturally anticipated?

If item 10 is “only anticipated”, document it instead of implementing it.
