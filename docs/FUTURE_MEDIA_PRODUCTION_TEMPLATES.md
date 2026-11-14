# Future Media Production Templates — product contract

Updated: 2026-11-10
Status: **FUTURE / OUTSIDE CURRENT MILESTONE**

This document records agreed future product requirements only. It does not change the active Rolling Autonomy milestone and must not be treated as authorization to implement Video Studio, captions, voice, avatar video, or new model/workflow routing before their approved sequence.

## 1. Product idea

Content OS should support reusable production templates for repeatable video situations and editing behaviors.

A template is not a flattened final MP4 and not a one-off prompt.

It is a durable production recipe describing:
- scene/performance pattern;
- camera/framing/motion expectations;
- dialogue/VO role;
- identity slot;
- source requirements;
- generation/replacement renderer requirements;
- edit/caption defaults;
- QA expectations;
- optional BrandKit constraints.

The same template should be reusable with different authorized/synthetic Identity Profiles.

Example templates:
- phone conversation / talking on the phone;
- driving a car;
- walking POV / follow shot;
- mirror/selfie UGC;
- sitting at a desk;
- product demonstration;
- talking-head explainer;
- reaction / listening / replying;
- entering/leaving a room;
- café / lifestyle conversation;
- property-tour host;
- beauty/get-ready sequence;
- hands/product close-up;
- car interior / passenger-seat dialogue.

## 2. Identity slot, not hard-coded character

The template should define an abstract identity slot.

Example:

```
template: DRIVING_CAR_FRONT_3Q
performance_source: driving_video_v3
identity_slot: PRIMARY_CHARACTER
renderer_capability: CHARACTER_REPLACEMENT
```

At execution time:

```
PRIMARY_CHARACTER -> IdentityProfile("modelka-a")
```

may resolve to:
- LoRA / adapter version;
- reference pack;
- renderer/model;
- identity guidance;
- consent/commercial-use state.

Do not hard-code a LoRA filename into the template.

The operator experience may feel like “swap the LoRA/character”, but the renderer abstraction remains responsible for whether the concrete implementation uses:
- LoRA;
- reference conditioning;
- character replacement;
- face/identity adapter;
- provider avatar ID;
- a combination of these.

The product contract is therefore:

**same performance template + different authorized Identity -> new identity-controlled output**

not:

**LoRA alone is guaranteed to solve every video identity-replacement case.**

## 3. Driving/performance template concept

A high-value path is reusable driving/performance footage.

Example:

`human driving video -> frozen performance template -> selected Identity -> character replacement -> QA -> VideoProject -> Review`

The system should preserve, where technically possible:
- body movement;
- camera movement;
- timing;
- gesture;
- interaction with props/environment;
- scene continuity.

The replaceable layer is the visible character/identity.

This supports reusable performance libraries such as:
- driving;
- phone call;
- walking;
- sitting;
- gesturing;
- presenting a product;
- reacting;
- looking at camera;
- entering/exiting;
- natural idle motion.

Each source clip/template should retain:
- ownership/provenance;
- performer consent;
- allowed commercial scope;
- camera/framing metadata;
- duration;
- motion characteristics;
- compatible identity renderer capabilities;
- QA history;
- template version.

## 4. Template parameters

A future production template should be parameterized rather than copied manually.

Potential parameters:
- Identity Profile;
- outfit/style preset;
- setting/background;
- camera crop;
- aspect ratio;
- dialogue/voiceover;
- duration;
- speed/pacing;
- CTA or lower-third content;
- caption style;
- BrandKit;
- language;
- destination/platform;
- renderer/model version.

Parameters must be explicit and auditable.

## 5. Caption / Subtitle Engine requirements

Content OS should eventually provide Descript-like editable captions rather than a destructive one-click effect.

Target flow:

`audio/video -> transcript/script alignment -> word timestamps -> semantic segmentation -> caption objects -> editable style/template -> render/export`

Critical invariant:

**Template animation must not silently shorten semantic subtitle timing.**

If a subtitle segment lasts from 02:55 to 02:59, a word that belongs to that active segment must not disappear at 02:57 merely because a visual preset has an internal word-exit animation.

A caption template may explicitly choose a replacement mode, but that behavior must be intentional and editable.

Required future caption capabilities:
- word-level timestamps;
- full-word preservation;
- editable segment start/end;
- editable per-word timing;
- editable line breaks;
- semantic line breaking;
- active-word highlighting;
- accumulate-until-segment-end mode;
- optional word-replace mode;
- safe zones;
- face/product avoidance where visual context supports it;
- BrandKit styles;
- reversible templates;
- no permanently burned captions during AI rough cut.

Caption objects belong to VideoProject / Video Studio, not to a standalone parallel subsystem.

## 6. Fully editable caption templates

A template should expose independently editable properties such as:
- font family;
- weight;
- font size;
- tracking;
- line height;
- max lines;
- alignment;
- position;
- stroke/outline;
- shadow;
- background;
- active-word color/style;
- word entry;
- segment entry;
- segment exit;
- scale/bounce;
- opacity;
- blur;
- rotation;
- easing;
- word persistence mode;
- safe-area rules.

Applying a template must never make the project non-editable.

The user should be able to alter one parameter without destroying the rest of the preset.

## 7. Font Registry

Content OS should maintain a durable Font Registry rather than treating fonts as arbitrary filenames.

Recommended source classes:
- OPEN_SOURCE;
- USER_LICENSED;
- BRAND_FONT;
- SYSTEM_FONT;
- future EXTERNAL_PROVIDER.

Open-source foundation may use Google Fonts / Fontsource or equivalent legally suitable catalogs.

The registry should track:
- family;
- styles/weights;
- variable axes;
- supported character sets/languages;
- local file/version/hash;
- source;
- license/provenance;
- workspace/profile scope;
- allowed use contexts;
- preview metadata.

Paid/brand fonts must remain scoped to the workspace/profile/license that permits them.

Do not assume a font available in a third-party application can legally be copied into Content OS.

The Caption/Creative/Video systems should select fonts by capability and brand fit, not only by literal name.

Example capabilities:
- high mobile readability;
- condensed bold;
- editorial serif;
- UGC grotesk;
- luxury display;
- Polish diacritics;
- Cyrillic support;
- variable weight.

## 8. Relationship to Video Studio

These features belong to the future structured Video Studio.

VideoProject remains source of truth.

Templates should create/edit structured objects:
- video clips;
- audio;
- captions;
- text;
- overlays;
- transitions;
- motion/effects;
- renderer-produced source clips.

AI and human editing should use the same timeline primitives.

Do not make template generation produce only an opaque final MP4.

## 9. Relationship to Identity & Avatar Engine

Performance templates depend on Identity & Avatar Engine abstractions.

Relevant renderer boundaries include:
- ImageIdentityRenderer;
- VoiceRenderer;
- TalkingAvatarRenderer;
- CharacterReplacementRenderer.

The template references an Identity Profile, never a raw LoRA/model filename as its product-level identity.

Changing Identity version, renderer, adapter/reference pack, or driving video should invalidate dependent identity QA.

## 10. Quality / suitability

A reusable template is not automatically good because generation succeeded.

QA should distinguish:
- identity consistency;
- anatomy/artifacts;
- prompt/brief compliance;
- motion coherence;
- temporal continuity;
- lip-sync where applicable;
- interaction with props/scene;
- preservation of desired performance;
- unintended character drift;
- contextual/marketing suitability;
- artistic execution.

Technical imperfection is not automatically failure.

Handheld movement, motion blur, exposure changes, hard flash, grain, jump cuts, speed ramps or similar properties may be intentional. Evaluate execution relative to intent and use.

## 11. Template library UX direction

Future UI may expose a searchable template library with categories such as:
- PERFORMANCE;
- UGC;
- TALKING_HEAD;
- CAR;
- PRODUCT;
- LIFESTYLE;
- PROPERTY;
- BEAUTY;
- EDUCATIONAL;
- AVATAR.

A template card may show:
- preview;
- intended use;
- supported aspect ratios;
- required inputs;
- compatible Identity capabilities;
- estimated production cost/latency;
- status: APPROVED / EXPERIMENTAL;
- editable parameters.

Selecting a template should start an editable production configuration, not a hidden black-box workflow.

## 12. Relationship to Model & Workflow Intelligence

Future Model & Workflow Intelligence may discover or benchmark renderers/workflows capable of executing a template.

The template contract must remain stable while underlying model/workflow implementations can evolve.

Example:

`DRIVING_CAR_FRONT_3Q + Identity A`

can be benchmarked across multiple character-replacement renderers.

Promotion of a renderer must depend on measured quality, identity consistency, cost, latency and failure rate, not community hype alone.

## 13. Agent-driven live timeline editing / MCP-style tool boundary

A target interaction pattern is the demonstrated **agent + live editor** workflow: the AI is not merely asked to render a finished video. It receives deterministic editing tools and operates the same visible project/timeline that the human can edit.

Target experience:

`operator brief/chat -> agent plan -> explicit timeline/tool operations -> live preview -> human edits/feedback -> further agent edits -> export`

The operator should be able to ask for changes such as:
- remove pauses / bad takes;
- tighten the hook;
- move a scene earlier;
- replace one shot;
- add B-roll;
- create or replace a generated shot;
- add and restyle captions;
- add music and duck it under speech;
- add text/lower thirds;
- change pacing;
- crop/reframe for 9:16;
- create alternate cut;
- undo/revert a particular agent change.

The VideoProject/timeline remains the source of truth throughout.

### Same primitives for human and agent

The editor should expose bounded deterministic operations such as:
- inspect_project;
- inspect_clip / inspect_transcript;
- split_clip;
- trim_clip;
- move_clip;
- reorder_clips;
- ripple_delete;
- add_media;
- replace_media;
- add_broll;
- add_caption / edit_caption;
- add_text;
- add_transition;
- set_volume;
- duck_music;
- change_speed;
- crop / scale / position;
- add_keyframe;
- apply approved effect/preset;
- generate_media_for_slot;
- preview;
- undo / redo;
- checkpoint;
- export.

Human UI actions and AI operations should converge on the same underlying project mutation layer where practical.

Do not maintain a hidden AI-only representation that later has to be translated back into the timeline.

### Live visible changes

Agent edits should appear in the timeline while work is happening or immediately after each bounded operation/batch.

The operator must be able to:
- scrub the result;
- inspect what changed;
- edit it manually;
- reject/revert AI edits;
- continue the conversation from the manually modified state.

Prefer explicit checkpoints/diffs or equivalent auditable operation history so a bad AI instruction does not require rebuilding the project.

### Tool protocol / MCP direction

Content OS should design the Video Studio edit surface as a stable tool API.

An MCP server or equivalent adapter may expose this API to external capable agents such as Codex/ChatGPT/Claude, but MCP itself is an integration boundary, not the VideoProject data model.

The internal Content OS editing agent should use the same bounded tool contract rather than manipulating raw timeline JSON arbitrarily.

Security and reliability requirements:
- validate every tool mutation server-side;
- reject invalid/out-of-range timeline operations;
- do not let an agent access files outside authorized project/library scope;
- expensive generation/render operations require bounded cost/resource controls;
- external agent access must never grant publishing permission;
- preserve undo/checkpoints and operation provenance.

### Generation inside the editor

Video generation should be available as one source operation inside the editable project.

Example:

`timeline has missing B-roll slot -> agent calls GenerativeMedia/Identity renderer -> generated clip -> QA -> insert into slot`

This is preferable to generating a complete opaque video externally and replacing the VideoProject.

The same applies to reusable performance templates:

`Driving template + selected Identity -> renderer output -> QA -> timeline clip`

The resulting clip remains replaceable/editable.

### Local-first relevance

For large source media and private creator footage, prefer local/project-near editing and proxy workflows where practical.

The architecture should not require uploading all original footage to an AI model merely to let an agent reason about and edit a timeline.

Use transcript, proxies, thumbnails, Visual Intelligence and bounded media inspection as agent context where possible.

### Reference product behavior

The desired interaction class is exemplified by current agent-driven editors where a capable model is connected to a real timeline over a tool protocol: the agent performs explicit edits, the timeline stays visible, and the human can continue editing the same project.

Content OS should match this **interaction model**, not depend on one vendor, one model or one hosted editor.


## 13. Explicit non-goals now

Do not implement this during Rolling Autonomy Slice F/G.

Do not:
- add VideoProject now;
- add timeline runtime now;
- add caption renderer now;
- download model packs now;
- add LoRA auto-swap runtime now;
- build template marketplace now;
- add font downloader now;
- add avatar replacement pipeline now.

This document is a future contract/backlog record only.

## 14. Intended future sequence

The likely dependency order remains:

1. finish Rolling Autonomy;
2. establish Video Studio / VideoProject foundation;
3. add editable timeline objects including captions;
4. add AI rough cut + transcript/alignment;
5. add Identity voice/avatar/video renderers;
6. add reusable performance/video production templates;
7. add model/workflow benchmarking and promotion;
8. connect performance results back to Campaign learning.

The sequence may be revised explicitly later, but implementation should not jump ahead silently.
