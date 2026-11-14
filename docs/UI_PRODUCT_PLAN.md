# Content OS UI / Product Plan V1

> Superseded for current UI rewrite layout/interaction decisions by `docs/ui/UI_REWRITE_SPEC_V2.md` (2026-11-11). Retained as historical product context.

Updated: 2026-10-31
Status: historical product context; not canonical for current UI implementation
Branch: ui-v1-product-foundation

## Product principle

The frontend must feel simple, visual and calm even when the backend is doing complex work.

Backend can be a monster. UI cannot look like one.

The user should always be able to answer four questions without opening diagnostics:
1. What content/media does the system currently have?
2. What is the system doing right now?
3. What is waiting for my decision?
4. Is anything blocked or broken?

## Commercial direction

Content OS should remain useful as a personal autonomous content system, while the UI and architecture should support future commercialization.

The product should not become a collection of unrelated AI features. New functionality must fit the media-to-publication lifecycle:

Ingest -> Understand -> Cull / Rank -> Edit -> Plan -> Create -> Review -> Schedule -> Publish -> Analyze -> Learn

Future AI culling and assisted editing are first-class extensions of Media Intelligence, not separate products bolted onto the side.

## Navigation V1

Primary:
- Review
- Calendar
- Library
- Analytics
- System

Secondary / contextual:
- profile switcher
- global system state
- profile settings
- source/integration setup

Technical pipeline diagnostics belong in System, not in the primary navigation.

## Information hierarchy

### Level 1: everyday user
Only business/product state:
- ready for review
- generating / analyzing
- scheduled
- published
- needs attention

### Level 2: advanced status
Human-readable subsystem state:
- research running
- media indexing
- AI quality
- publishing
- account connection

### Level 3: diagnostics
Technical details:
- session IDs
- job types
- retries
- API errors
- provider/model state

## Review

Review is the default home and must always render a meaningful surface.

States:
1. READY: real proposal card with media, copy, context and decision actions.
2. WORKING: persistent visual card explaining what stage is currently running and what will appear next.
3. COVERED / IDLE: calendar is healthy, nothing needs approval.
4. BLOCKED: clear problem state with human-readable reason and route to System.
5. NO_MEDIA: profile has no indexed source yet and the next action is obvious.

Never render a blank area that is indistinguishable from a crash.

Review actions:
- approve
- reject
- more like this
- edit copy
- switch among up to 3 AI-selected variants

## Library

Library is a visual product surface, not a database table.

V1:
- responsive dense media grid
- preview visible immediately after ingest, before AI analysis
- clear analysis state badges
- media type indicator
- quality score when known
- click opens a large detail/lightbox panel
- source/path metadata is secondary, not dominant
- filters/search remain accessible without overwhelming the grid

Future culling-ready structure:
- All
- Picks
- Rejected
- Unreviewed
- Duplicates / Similar
- People
- Video
- Shoots / Sessions

Future asset detail:
- scene/group
- rank within series
- sharpness
- exposure
- faces / eyes
- composition
- similarity
- AI reasoning
- edit state
- usage history

## Calendar

Calendar is the editorial control surface:
- real media thumbnails where available
- state visible at a glance
- month rhythm must be readable
- click opens a side panel, not a separate technical screen
- post detail includes media, copy, date/time, platform, rationale and pipeline state

## Analytics

Analytics must answer not only what happened, but what the system learned.

Show:
- KPI trends
- strongest themes
- format performance
- timing/frequency experiments
- research signals
- recommendations
- confidence / evidence behind strategy changes

## System

System contains:
- integrations
- autonomy permissions
- publishing permissions
- readiness
- local models
- GPU / ComfyUI
- Drive / Meta / TikTok
- background jobs
- errors
- PUBLISH_UNKNOWN reconciliation
- advanced profile policy

Normal users should rarely need this screen.

## Visual direction

Dark professional creative-tool aesthetic.
Reference qualities: Lightroom / Linear-class density and hierarchy, not decorative SaaS glassmorphism.

Rules:
- media first
- restrained accent color
- strong typography hierarchy
- large previews where decisions are visual
- compact metadata
- subtle motion only when it communicates state
- no fake gradients / glowing AI clichés
- empty/loading/error states receive the same design attention as populated states

## Backend direction

The backend remains modular and deep:
- persistent job/session engine
- provenance-aware research
- performance learning
- reusable media index
- embeddings
- fingerprints / perceptual dedupe
- quality models
- scene grouping
- culling ranker
- generation orchestration
- copy
- scheduling
- publishing ledger
- analytics feedback
- future editing recipes/profiles

UI should consume stable human-facing state contracts instead of exposing internal backend complexity directly.

## Execution order

### Phase 1 - Product shell and visible state
- [ ] simplify navigation to Review / Calendar / Library / Analytics / System
- [ ] remove global irrelevant actions from every screen
- [ ] add persistent system/profile state in shell
- [ ] redesign Review persistent states

### Phase 2 - Visual Library
- [ ] immediate thumbnail grid
- [ ] asset state badges
- [ ] large asset preview/detail drawer
- [ ] prepare filter tabs for future culling
- [ ] preserve current Drive/local ingest

### Phase 3 - Editorial Calendar
- [ ] media-backed month cards
- [ ] side detail panel
- [ ] clear production/review/publish states

### Phase 4 - Analytics and System
- [ ] insight-first analytics
- [ ] move pipeline diagnostics to System
- [ ] simplify integrations/readiness for normal users
- [ ] expandable advanced diagnostics

### Phase 5 - AI Culling backend
- [ ] scene/sequence grouping
- [ ] technical quality features
- [ ] face/eye/expression scoring
- [ ] near-duplicate ranking
- [ ] best-of-series selection
- [ ] configurable culling target
- [ ] learn from user picks/rejects
- [ ] export selections / handoff to editing

### Phase 6 - Assisted editing
- [ ] editing profiles / recipes
- [ ] batch normalization
- [ ] per-shoot consistency
- [ ] review before destructive/export operations

## Current implementation target

First implementation slice:
1. new navigation and shell hierarchy
2. Review that never disappears and explains working/idle/blocked states
3. Library media-first grid
4. asset lightbox/detail panel
5. no backend pipeline behavior changes

This slice should be visually coherent enough to establish the design language for the rest of the product.
