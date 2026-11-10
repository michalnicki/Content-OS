# Identity & Avatar Engine — roadmap contract

Updated: 2026-11-10  
Status: **E2 DOMAIN AND E3 FIXED STILL EXECUTION IMPLEMENTED; WORKSTATION IDENTITY QUALITY / VOICE / VIDEO PENDING**

## Purpose

Content OS should be able to produce content with a durable virtual or owner-authorized identity, not only generic generated media.

The target capability is:

`Content intent -> script/brief -> identity selection -> image/video/voice generation or replacement -> QA -> Review`

Identity is a reusable production primitive. It must not be hard-coded into one ComfyUI graph, one provider or one social profile.

## 1. Canonical concept: Identity Profile

E2 implements the durable IdentityProfile referenced by production artifacts and artifact Content Runs. Future generation jobs will resolve that canonical domain; execution is not implemented by the foundation.

An Identity Profile may contain:

- stable identity ID and display name;
- owning Workspace;
- allowed Profiles / campaigns;
- identity type, e.g. owner, employee, licensed talent, fictional AI persona;
- face/reference image pack;
- body/character reference pack;
- image LoRA / adapter reference and version;
- video identity / character adapter reference and version;
- voice profile / cloned voice reference;
- speaking/personality style guidance;
- outfit / style presets;
- preferred image/video workflows;
- provider-specific IDs where needed, e.g. cloud avatar provider;
- provenance and version history;
- consent / ownership / commercial-use state.

Profiles and production jobs should reference an Identity Profile by ID. They should not need to know the concrete LoRA filename, provider avatar ID or voice model implementation.

Example:

`identity = michal`

may resolve internally to:

`image LoRA v4 + voice profile v3 + video avatar provider/workflow + reference pack`.

## 2. Renderer/provider abstraction

Do not couple the domain model to one vendor or one local model.

Use provider-style boundaries such as:

- `ImageIdentityRenderer`
- `VoiceRenderer`
- `TalkingAvatarRenderer`
- `CharacterReplacementRenderer`

Potential implementations may include:

- local ComfyUI workflows;
- local TTS / voice-cloning models;
- cloud avatar/video APIs;
- future rented GPU workers.

The production artifact should retain which renderer/model/version produced it.

## 3. Capability layers and implementation sequence

Production Artifacts v1 (Slice E) is implemented. The identity foundation previously called
E1 in this document is now **E2 — Identity Foundation / Character Library**, following that
production foundation. Its implemented contract is `IDENTITY_CHARACTER_LIBRARY_V1.md`.
E3 fixed still execution is documented in `IDENTITY_STILL_GENERATION_V1.md`; remaining layers below are named future
capabilities rather than competing historical E-numbers.

### E2 — Identity Foundation / Character Library (formerly E1)

- Identity Profile domain;
- ownership/consent metadata;
- reference packs;
- LoRA / adapter / model version references;
- voice profile references;
- provider IDs;
- allowed profile/campaign relationships;
- provenance.

### E3 — identity-controlled still images (fixed-workflow automated contract)

E3 uses frozen Identity bindings with one trusted fixed Comfy workflow, explicit resource/parameter mapping, the existing queue and QA/Review. Actual consistency/identity similarity remains workstation acceptance, not an automated claim.

Requirements:

- deterministic identity selection;
- generation provenance;
- versioned LoRA/adapter;
- identity consistency QA;
- normal anatomy/artifact/brief-fit QA;
- output enters Library with Identity provenance.

### Future — voice identity

Support script -> voice audio using the selected Identity Profile.

Requirements:

- local and/or provider adapter;
- explicit ownership/consent state for cloned real voices;
- stable voice profile version;
- generated audio provenance;
- pronunciation/language support;
- Reviewable output when used as a standalone artifact.

### Future — talking avatar

Support:

`script -> voice -> avatar video -> QA -> Review`

The renderer may use a reference image/character, generated voice or supplied audio.

QA should cover at least:

- identity consistency;
- lip-sync;
- visible artifacts;
- facial/anatomical quality;
- script/audio match;
- output duration/completeness.

### Future — performance / character replacement

Support a human-recorded driving video as production input:

`driving video -> identity/character replacement -> QA -> Review`

The system should preserve useful motion/camera/performance while replacing the visible character where the selected renderer supports it.

This enables an operator/actor to record natural body movement while the final content uses a consistent virtual brand persona.

### Future — Avatar QA and identity memory

Persist reusable QA/provenance so unchanged successful outputs do not require unnecessary expensive re-analysis.

Identity QA should be version-aware. Changing:

- source media;
- Identity Profile version;
- LoRA/adapter;
- renderer/model;
- reference pack;

must invalidate any verification that depends on the changed input.

## 4. Relationship to Production Artifacts

Identity & Avatar Engine belongs under Slice E / Production Artifacts.

It should use the same durable production lifecycle rather than creating a parallel "avatar project" hierarchy.

Example:

`Content Run -> Reel Script -> Voice Artifact -> Avatar Video Artifact -> QA -> Review`

or:

`Content Run -> Shot Brief -> Human Driving Video -> Character Replacement -> Final Video -> Review`

The implemented Production Board and E2 identity selection provide durable foundations; generation of these avatar/video artifacts remains future work.

## Future reusable performance/video templates

Reusable driving/performance templates, Identity-slot swapping, editable caption templates and Font Registry requirements are recorded in `docs/FUTURE_MEDIA_PRODUCTION_TEMPLATES.md`.

These remain **FUTURE / OUTSIDE CURRENT MILESTONE**. The product-level template references an Identity Profile and renderer capability; it must not hard-code a raw LoRA filename or assume LoRA alone is sufficient for every character-replacement case.

## 5. Relationship to Video Studio

Avatar generation/replacement is an input-production capability, not the Video Studio source of truth.

The later Video Studio should receive generated or replaced clips as normal media sources and edit them through the same VideoProject/timeline primitives as human-shot material.

Do not make Video Studio responsible for identity generation itself.

## 6. Business use cases

### Brand owner / expert avatar

A real business owner can create approved content without recording every final take:

- owner-controlled visual identity;
- owner-controlled cloned voice;
- script generated from Brand Brain;
- talking-head or hybrid video;
- human Review before scheduling.

### Virtual brand ambassador

A Workspace can own a fictional AI persona with:

- consistent appearance;
- voice;
- personality;
- wardrobe/style rules;
- Brand Brain relationship;
- repeatable image/video production.

### AI creator / virtual model

Each AI creator may have:

- identity LoRA/reference pack;
- body/style rules;
- voice;
- motion/performance style;
- allowed content tiers;
- publication profiles;
- identity QA thresholds.

This turns the creator from a collection of prompts into a durable virtual identity managed by Content OS.

### Performance replacement

An operator or actor records natural movement and interaction with products/locations. The final character is replaced using the selected Identity Profile.

This should be treated as a production source mode, similar to existing Library, recorded/uploaded media, stock and generated media.

## 7. Safety / consent / provenance

For any real person's face, body identity or voice:

- require explicit ownership/authorization metadata;
- keep provenance;
- make the selected Identity Profile visible to the operator;
- preserve renderer/model/version;
- support revocation/disable state;
- do not silently infer permission from possession of reference files.

Fictional AI identities should be marked as fictional/synthetic in the domain model.

Any future disclosure/watermark policy should be implemented at publication/policy level rather than buried inside individual generation workflows.

## 8. Architecture constraints

Do not:

- hard-code avatar identity into one ComfyUI workflow;
- store the only identity definition in workflow JSON;
- create separate orchestration for avatar content;
- make a cloud vendor the canonical Identity record;
- treat generation-time intended metadata as verified identity QA;
- bypass Review because the asset was generated internally;
- make avatar generation synonymous with publishing.

Review remains the normal human approval gate.

## 9. Scheduling priority

Current implementation order remains:

- Slice D — Review Feed + post-approval scheduling;
- Slice E — Production Artifacts / Production Board;
- E2 — Identity Foundation / Character Library after Production Artifacts v1;
- E3 — fixed identity still execution; real GPU/identity quality acceptance remains open;
- Slice F — multi-profile orchestration;
- Slice G — Command Center.

The Identity domain should be considered when designing Slice E so Production Artifacts can reference an identity from the beginning.

Slice D/E acceptance is recorded in their contracts. E2 does not implement avatar/video execution or close Rolling Autonomy.

## 10. Future end-to-end execution acceptance target

A useful first end-to-end Avatar milestone would be:

1. create/select one Identity Profile;
2. attach an image LoRA/reference pack;
3. attach an authorized voice profile;
4. generate one short script;
5. synthesize voice;
6. generate one short talking-avatar video;
7. run identity/lip-sync/visual QA;
8. deliver the candidate into the existing Review flow;
9. retain all provenance and identity version references;
10. replay/restart without duplicate generation when a valid receipt already exists.

A second acceptance target should cover:

`driving video -> character replacement -> QA -> Review`.
