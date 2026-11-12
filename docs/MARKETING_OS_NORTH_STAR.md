# Content OS — Marketing OS North Star

Updated: 2026-11-02  
Status: binding long-term product direction. This document supersedes earlier assumptions that the private AI creator/modelka workflow is the primary commercial product.

## Product thesis

Content OS is intended to become an autonomous marketing operating system for a solo operator or small team.

The user should be able to start with a high-level business brief such as:

> "I need a leasing campaign for entrepreneurs."

Content OS should then be able to research, propose strategy, design the funnel, create campaign concepts, hooks and scripts, plan production, source or generate media, quality-check each component, assemble editable creative/video projects, route them through human Review, publish/run paid media under explicit policy, measure business outcomes and use those results to improve the next iteration.

The goal is not one giant agent that "does marketing". The system should be a set of specialized, auditable modules sharing one campaign context, one Brand Brain and one performance memory.

## Campaign is the top-level business object

The commercial system should evolve from post-centric orchestration toward a Campaign Core.

A Post, Reel, Ad, Carousel, Brochure or Landing Page is an output of a campaign, not the parent object.

Campaign should eventually own or reference at least:

- workspace/profile;
- business objective;
- offer/product/service;
- audience/segments;
- market/region/language;
- research evidence;
- positioning/angles;
- funnel definition;
- BrandKit / Creative DNA;
- content concepts;
- scripts/hooks/CTAs;
- production plan;
- creative/video/web outputs;
- organic distribution plan;
- paid-media plan;
- experiments;
- budget/policy constraints;
- performance, conversions and revenue;
- learnings / next-iteration recommendations.

Target lifecycle:

Brief
-> Research
-> Strategy
-> Funnel
-> Concepts
-> Hooks / Scripts
-> Production Plan
-> Asset acquisition
-> AI Quality
-> Human Review
-> Creative / Video assembly
-> Final QA
-> Organic / Paid distribution
-> Performance / Revenue
-> Learning
-> Next iteration.

## One-sentence campaign experience

The desired UX is that a user can enter a short brief and receive a coherent campaign proposal without manually writing every intermediate artifact.

Example:

"Leasing campaign for small-business owners."

Content OS should be able to produce:

- target audience hypotheses;
- researched pain points and objections;
- campaign angles;
- funnel stage(s);
- several hooks;
- scripts;
- CTAs;
- shot lists;
- organic post variants;
- paid creative variants;
- production requirements;
- recommended metrics;
- test plan.

The user should approve/reject/edit strategic outputs before costly or external actions.

## Marketing Tinder / Review remains the primary human gate

Human Review is not only for final posts.

Any high-value decision can use the same decision UX:

- campaign direction;
- hook;
- script;
- creative;
- generated/stock scene;
- rough cut;
- ad recommendation.

Primary actions:

- Approve;
- Decline;
- More like this;
- Edit / Replace;
- Regenerate when generation is appropriate.

Review feedback is durable learning data.

## Product module separation

### 1. Commercial Creative Studio

Customer-facing commercial production:

- social graphics;
- ad creatives;
- carousels;
- brochures;
- campaign collateral;
- future web/landing-page components.

Uses BrandKit + Creative DNA and the existing Creative Engine rule:

AI may generate assets, but final critical typography, logos, prices, CTA and layout should remain structured/editable and deterministically rendered whenever practical.

### 2. Video Studio

A general customer-facing non-linear editor / production engine.

The core rule is:

> AI edits the same structured timeline that the human edits.

AI must not default to producing an opaque final MP4 that cannot be corrected.

The durable source of truth should be a structured VideoProject.

Conceptual structure:

VideoProject
- canvas: width / height / fps / duration;
- tracks;
- clips;
- audio;
- captions;
- graphics;
- transitions;
- effects;
- markers;
- project/version metadata.

Required track concepts:

- VIDEO;
- B_ROLL;
- AUDIO / VOICE;
- MUSIC;
- CAPTION;
- TEXT / GRAPHICS.

Every clip should preserve at least:

- asset/source identity;
- source in/out;
- timeline start/end;
- trim;
- speed;
- crop/position/scale;
- opacity;
- audio gain;
- provenance/license metadata where relevant.

Captions must be editable structured objects, not permanently burned into generated video during AI editing.

A caption segment should support:

- text;
- start/end;
- line breaks;
- font;
- size;
- position;
- word highlighting;
- style/animation;
- brand rules.

The UI target is a normal editable timeline:

- drag & drop;
- trim;
- split;
- ripple delete;
- reorder;
- snapping;
- caption editing;
- track visibility/lock;
- undo/redo;
- basic transitions;
- simple effects;
- audio controls.

AI and human operations should call the same editing primitives where possible:

- split_clip;
- trim_clip;
- move_clip;
- delete_clip;
- ripple_delete;
- add_broll;
- add_caption;
- edit_caption;
- add_transition;
- set_volume;
- duck_music;
- change_speed;
- add_zoom / crop;
- replace_scene.

"AI Edit" should create a proposed editable timeline, not a flattened render.

Possible AI Edit profiles:

- Dynamic Reel;
- Talking Head;
- Property Tour;
- Beauty;
- Product Ad;
- Cinematic;
- Educational / Explainer.

The profile is a starting strategy, not a destructive preset.

#### Deferred delivery path: Auto-Edit before a full in-app NLE

Future option only, **not an active UI Rewrite or Rolling Autonomy checkpoint**. First validate a narrowly scoped, editable AI rough-cut outcome using an existing desktop editor (CapCut is a candidate), before investing in a full proprietary timeline UI.

- Start with one 30–60-second vertical Reel built from approved Library/ComfyUI media, script, voice-over, aligned captions, music, scene timing, and basic motion.
- AI prepares an editable multi-track project; a human can inspect and correct individual clips, captions and timing. Human Review and existing publishing safety remain unchanged.
- Keep the canonical structured `VideoProject`, asset identity, provenance, edit operations and approvals in Content OS; any editor-specific project format is an **export adapter**, not the internal model of truth.
- Test the generated project in the actual target editor/version on Windows. CapCut project files are not a guaranteed stable public integration contract; record compatibility limits before promising customer support.
- Success gate: open a generated project in the editor, play it correctly, and edit individual scene/caption/audio layers without rebuilding the timeline. No claim of completion from an MP4-only render.
- Only after validating this effect, consider native Content OS playback/timeline/export built on the same editing primitives. This is a future decision, not authorization to start Video Studio or divert work from UI quality, core automation, or real-world acceptance.


### 3. Private Creator Studio

The AI creator/modelka workflow is a private/internal vertical for the operator and must be isolated from the standard commercial product surface.

It may reuse:

- Campaign Core;
- Strategy;
- Review;
- Library;
- Analytics;
- worker infrastructure;
- Video Studio;
- shared provider abstractions.

But creator-specific logic such as:

- creator content tiers;
- private monetization workflows;
- fixed ComfyUI identity generation;
- creator-specific reference/prompt rules;

must not leak into ordinary customer onboarding, BrandKit, Creative Studio or commercial SMM defaults.

It should be protected by explicit profile type/policy/feature flags and remain a separate production line.

This supersedes earlier product wording that treated the modelka workflow as the primary commercial business vertical.

## Production planning: source-agnostic scenes

A script should be decomposable into structured production scenes/shots.

For each scene the system should know:

- purpose in script;
- dialogue/VO;
- expected duration;
- desired framing/motion;
- media requirements;
- brand constraints;
- acceptable source types;
- QA status;
- replacement options.

Each scene can use one of several acquisition modes.

### Record myself / customer records

The system generates a practical shot list:

- what to say;
- framing;
- duration;
- camera/movement;
- required B-roll;
- notes.

Uploaded footage is matched to planned scenes automatically where confidence is high.

### Existing Library

Search indexed customer assets first when they fit the brief and quality threshold.

### Stock

Introduce a StockProvider adapter instead of coupling the product to one library.

A stock result must preserve:

- provider;
- source URL / external ID;
- preview;
- license/provenance;
- attribution requirements where applicable;
- commercial-use status;
- acquisition timestamp.

Do not scrape or silently reuse unknown-license media.

### Generated

A GenerativeMedia adapter may create the required scene/shot when appropriate.

Generation prompt/context should be derived from:

- campaign;
- BrandKit;
- Creative DNA;
- script/scene;
- references;
- platform/format.

The generation backend is replaceable and subject to licensing/cost/quality policy.

### Hybrid

Hybrid production is a first-class mode.

A single Reel may combine:

- self-recorded talking head;
- existing customer footage;
- licensed stock;
- generated B-roll;
- Creative Engine text/graphics.

Do not force one source type for the whole video.

## Scene-level QA and replacement

Quality control should be granular.

If 75% of a video is accepted and one scene fails, the system should replace only the failed scene.

Example state:

- Scene 1: accepted;
- Scene 2: accepted;
- Scene 3: accepted;
- Scene 4: QA failed;
- Scene 5: accepted.

Replacement actions:

- Regenerate;
- Find stock;
- Use Library alternative;
- Record myself;
- Upload replacement;
- Edit requirements.

Do not regenerate/rebuild the whole campaign asset when one bounded component can be replaced.

QA may include:

- technical image/video quality;
- artifacts;
- framing;
- brand fit;
- scene/script relevance;
- continuity;
- identity consistency where applicable;
- caption/text safety;
- commercial rights/provenance;
- platform-safe areas.

## Automated rough cut

After scenes pass QA, Video Studio may construct a rough cut automatically.

Possible operations:

- silence removal;
- transcript alignment;
- duplicate/bad-take detection;
- scene ordering;
- pacing;
- B-roll insertion;
- caption generation;
- line-break optimization;
- punch-ins / reframing;
- beat-aware cuts where appropriate;
- music placement;
- audio ducking;
- basic transitions;
- BrandKit graphics;
- CTA/end card.

The result remains editable before final export.

## Brand Brain

BrandKit + Creative DNA should become shared infrastructure for every commercial output.

The same brand context should constrain:

- copy;
- graphics;
- video captions;
- lower thirds;
- motion graphics;
- thumbnails;
- ads;
- brochures;
- future landing pages/websites.

Brand Brain should include formal brand rules and learned recurring preferences.

## Funnel Graph

Campaign Strategy must understand the difference between objectives and funnel stages instead of treating every campaign as "make a post and optimize engagement".

Represent the customer journey as a Funnel Graph.

Examples of nodes/events:

- impression;
- video view;
- engagement;
- profile visit;
- site visit;
- landing-page view;
- product view;
- lead;
- booked call;
- checkout;
- purchase;
- repeat purchase;
- upsell/reactivation.

Campaign strategy should decide which transitions are relevant for the business.

Example:

Cold audience
-> educational Reel
-> 50% video viewer
-> retargeting
-> landing page
-> lead
-> sales contact.

Another business may use:

Reel
-> profile visit
-> website
-> product view
-> cart
-> purchase
-> repeat purchase.

Do not hard-code one universal funnel.

## Organic and paid objective awareness

Success metrics depend on campaign objective.

Awareness may optimize:

- reach;
- qualified video views;
- attention/retention;
- CPM;
- engagement where strategically relevant.

Consideration may optimize:

- landing-page views;
- profile visits;
- content consumption;
- lead-magnet actions;
- retargeting-pool growth.

Conversion may optimize:

- leads;
- booked calls;
- purchases;
- CPA;
- ROAS;
- revenue.

Retention/expansion may optimize:

- repeat purchase;
- upsell;
- reactivation;
- LTV.

Do not judge every campaign by views, and do not judge awareness campaigns only by immediate purchases.

## Ads orchestration

Paid-media automation should consume the same Campaign Core, Brand Brain and performance memory.

The Ads system may eventually:

- propose campaign structure;
- create ad groups/ad sets;
- attach creatives;
- create controlled copy/creative variants;
- recommend audiences;
- recommend test budgets;
- run experiments;
- stop/downweight weak variants;
- scale winners within policy;
- create new hypotheses.

Existing Ads policy modes remain the safety boundary:

- OBSERVE;
- RECOMMEND;
- APPROVE;
- AUTOPILOT.

AUTOPILOT does not mean unlimited authority.

Budget caps, daily-change limits, account limits, objective constraints, audit logs, platform policy and external-write permissions remain mandatory.

Material budget/spend changes must be explainable and reversible.

## Experiment discipline

When the system wants to learn which variable caused an improvement, variants should differ in a controlled meaningful dimension where possible.

Examples:

- hook;
- opening visual;
- CTA;
- audience;
- offer framing;
- thumbnail.

Do not vary every dimension simultaneously and then claim causal learning.

## Performance memory is the moat

Content OS should learn not only which post received views, but why a campaign/creative may have worked.

Persist context such as:

- campaign;
- objective;
- audience;
- funnel stage;
- research evidence;
- angle;
- hook;
- script;
- CTA;
- production source mix;
- creative/video characteristics;
- duration/pacing;
- organic metrics;
- paid metrics;
- conversions;
- revenue;
- human Review feedback.

Future strategy should use this history with confidence/sample-size controls.

Example useful learning:

- financial pain-point hooks outperform generic product hooks for this brand;
- real talking-head + real B-roll converts better than fully generated video;
- 25–35 second creatives outperform 45–60 seconds for this campaign type.

Do not generalize from one noisy result.

## Website / Landing Page Studio — future extension

Web creation is a future channel of the same Campaign/Brand system, not a separate random AI website builder.

Campaign provides:

- offer;
- audience;
- funnel role;
- CTA;
- proof;
- objections.

Brand Brain provides:

- typography;
- colors;
- visual system;
- imagery;
- component style.

A future Web Studio can then assemble editable landing pages/components, for example:

Hero
-> Problem
-> Solution
-> Benefits
-> Social proof
-> FAQ
-> CTA.

Performance and conversion data should feed back into Campaign learning.

## Enterprise direction

The architecture should be capable of scaling toward high-governance brands, but the product must not claim that one person can literally replace a global enterprise agency.

Enterprise-level customers additionally require:

- approval chains;
- roles/permissions;
- rights management;
- compliance;
- audit;
- procurement;
- SSO;
- SLA;
- regionalization/localization;
- brand governance.

The realistic product promise is that one skilled operator can execute work that previously required a much larger marketing team, while retaining human approval and governance.

## Product architecture summary

                              CONTENT OS CORE

          Campaign Core / Research / Strategy / Brand Brain
        Library / Review / Calendar / Publishing / Analytics / Ads
                              |
        +---------------------+----------------------+
        |                     |                      |
        v                     v                      v
 Commercial Creative      Video Studio       Private Creator Studio
 Studio                   editable NLE       operator-only vertical
 graphics / ads           AI rough cut       ComfyUI/generation
 brochures                captions           creator-specific tiers
 BrandKit layouts         stock/generate     creator references
        |                     |                      |
        +---------------------+----------------------+
                              |
                              v
                     Quality + Human Review
                              |
                              v
                    Organic / Paid / Future Web
                              |
                              v
                  Performance / Conversion / Revenue
                              |
                              +----> Campaign learning loop

## Non-goals / anti-patterns

Do not build:

- one monolithic unbounded "marketing agent";
- prompt -> final flattened creative as the default workflow;
- prompt -> final uneditable MP4 as the default video workflow;
- creator-specific/private content logic into ordinary commercial onboarding;
- automatic ad spend without explicit policy and budget guardrails;
- stock/generative assets without provenance/licensing metadata;
- a separate disconnected AI tool for every output type;
- a website builder disconnected from Campaign/Brand context;
- performance optimization based on invented or weak evidence.

## Implementation principle

New modules should connect to the same durable objects and Review/Analytics loop rather than creating parallel silos.

Before implementing a substantial future feature, ask:

1. Which Campaign decision does it support?
2. Which durable object owns the state?
3. Can both AI and human edit the same structured representation?
4. How does it enter Quality/Review?
5. How is its outcome measured?
6. How does the learning feed the next campaign?
7. Is customer-facing functionality cleanly separated from private Creator Studio logic?
