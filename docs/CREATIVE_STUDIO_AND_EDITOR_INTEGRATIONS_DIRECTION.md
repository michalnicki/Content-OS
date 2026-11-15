# Creative Studio + Professional Editor Integrations — Direction (2026-11-15)

Status: **APPROVED product direction for graphics and integrations; NOT a new active implementation milestone.**
The narrative AI video edit described below is a **research / feasibility proposal**, not an accepted production-quality guarantee.

## Decision and why

Content OS is an AI-first **creative orchestrator**, not a replacement for every professional editing application. It should keep the complete Campaign -> Content/Production -> QA -> Human Review -> Distribution -> Analytics loop in one product while allowing users to move seamlessly between built-in creation and familiar professional software.

**Do not remove the internal graphic composition editor.** The approved graphics concept is intentionally much smaller than Canva/Photoshop:

1. Brief + BrandKit + structured copy / CTA.
2. Creative Direction plans layout, subject, hierarchy and negative space *before* image generation where useful.
3. Generation produces a photo/background/asset, not baked-in critical copy.
4. AI Layout / composition uses structured, independently editable text, image, logo, price and CTA objects.
5. Deterministic renderer provides the final branded image and an editable project.
6. Operator may resize, move, crop, recolor, change fonts or text, reorder layers, undo/redo, and edit with targeted prompt instructions.
7. Versions, provenance, QA and existing Human Review remain binding.

Preserve existing Creative Engine contract:
`Brief -> Copy -> Creative Direction -> Layout Recipe -> Assets -> Deterministic Brand Composition -> Render -> Creative QA -> Review`.
Do not introduce a parallel Creative model or pipeline.

**Built-in editor scope:** simple static graphics, ad images and carousels. Object transforms, positioning, typography, small visual effects (e.g. shadow/stroke), cropping, layers, previews and basic export. No Photoshop-class masking/retouching, advanced vector illustration, animation suite or unrelated NLE features.

**Professional handoff:** Photoshop first. Preferred UX: export/reconstruct a layer-based, editable document (e.g. PSD) and eventually a Content OS companion UXP panel for supported operations and project sync. Validate font, linked asset, unsupported effect and round-trip behavior; never describe JPEG import as editable PSD integration. Photoshop must be optional, not a subscription requirement imposed on every customer.

**Canva:** optional / lower-priority integration, not a required AI engine, design-quality dependency or paid subscription for default use. Bad outcomes from Canva AI are not solved simply by using its API. Our layout decisions, quality control and generation should be independent where feasible.

**Video:** do not invest in a full native professional NLE (codecs, color pipeline, advanced effects, complex media interchange). Keep a structured, editable **edit decision / rough-cut plan** with source references and timings (not necessarily a full in-house rendered timeline). Favor integrations with DaVinci Resolve and Premiere Pro, with export/handoff via adapter/format capabilities where supported. Preserve edits, provenance and ability for humans to refine in their existing editor. No final opaque MP4 as the only editable source.

## UX: one workflow, not necessarily one embedded window

- Creative Studio should show the image-generation -> layer-composition -> review path directly inside Content OS.
- A user can run automatic production, modify the built-in project with prompts/direct manipulation, or open a supported project in an existing professional editor.
- External apps remain responsible for their specialized edit project; Content OS owns the brief, Campaign/ContentItem relationships, selection decisions, project references and versions, approval, publishing, metrics and permissions.
- Embedded third-party editor is not a general requirement: use an embed SDK only where explicitly supported and licensed. Prefer native plugins for desktop software and proper deep links / export-import for other products.
- Integrations use explicit scoped capabilities and supported operations, not unrestricted LLM-generated code or indiscriminate OS automation.
- External changes to assets/copy/destination invalidate prior relevant QA/compliance approvals until rechecked.
- Workspace/Profile isolation, source/licensing/provenance and Human Review before external writes remain unchanged.

## Candidate: narrative-aware AI rough cut (FEASIBILITY, not production commitment)

Use case: given ~25 minutes of raw footage, request a ~3 minute **meaningful**, engaging, goal-specific film. This is *not* equivalent to selecting arbitrary "high-energy" scenes or deleting pauses.

Proposed staged architecture, to validate with real video samples:

1. **Ingest & alignment:** retain original source media and reliable source timecodes, speech transcription with word-level timestamps, speaker diarization, shots/scenes, visual observations, audio and technical-quality signals. Cache indexed analysis and support resuming.
2. **Semantic scene map:** for each passage identify who/what/when, the claims, visual evidence, importance, redundancies, story dependencies, tonal/energy cues, possible hooks, and timestamped provenance. Use transcript plus scene imagery, not transcript alone.
3. **Editorial brief:** target audience, platform, length, purpose (inform/entertain/generate leads), mandatory facts, brand rules, allowed tone and CTA. Different briefs should produce legitimately different cuts from the same source.
4. **Narrative plan:** build a coherent beginning/middle/end or other suitable format, choose the viewer's central question, preserve setups and payoffs, select supporting examples and avoid context-stripping, deceptive jumps or fabricated quotes.
5. **Edit decision list:** pick source ranges and order, timing, B-roll and on-screen text suggestions, transitions only where warranted; estimate length and pacing; preserve mappings to originals and confidence/uncertain moments. Don't forcibly fit 3:00 if evidence is insufficient.
6. **Validation:** check narrative coherence, source-to-output fidelity, continuity, source rights, speech cut quality and target duration. Flag missing pieces for reshoot/voice-over/human decision rather than inventing content.
7. **Editable output:** assemble supported rough cut as native Resolve/Premiere operations or via an interchange format (e.g. OTIO/FCPXML/EDL as capabilities permit) and allow professional corrections. Render preview only as a derivative of the edit plan.
8. **Learning:** use owned post analytics and approved business outcomes after publication to update *hypotheses* about audience retention and conversions; don't claim to predict real conversion from video pixels alone. Favor controlled comparisons, no invented causal scores.

First practical acceptance should compare several diverse source videos and two distinct editorial briefs against manual cuts:
- key facts preserved; story comprehensible to a new viewer;
- no incorrect source-to-edit timestamps or cut-off speech;
- good hook/pace without context removal;
- usable editable handoff into the chosen professional NLE;
- substantial reduction in manual assembly work;
- human editor preference and post-publish retention measured separately.

Current limits: long-video temporal/narrative comprehension, creative judgment, quality of transcription and edit interchange are imperfect. A high-quality rough cut and transparent operator review are credible near-term targets, not a guaranteed finished commercial edit.

Supporting research/background:
- Apple LVSum long-video timestamp-aware summarization (2026): https://machinelearning.apple.com/research/lvsum-video-summarization
- HIVE narrative-aware editing (EMNLP 2025): https://aclanthology.org/2025.emnlp-industry.185/
- MEDit-Bench (2026): https://arxiv.org/abs/2607.25300
- Premiere UXP API: https://developer.adobe.com/premiere-pro/uxp/ppro-reference/
- OpenTimelineIO: https://opentimelineio.readthedocs.io/en/v0.15/
- Premiere text-based editing: https://helpx.adobe.com/premiere/desktop/edit-projects/edit-video-using-text-based-editing/edit-sequences-using-text-based-editing.html

## Delivery boundaries

**OUTSIDE CURRENT MILESTONE** for new graphics/editor integrations and advanced video AI. Do not start implementation on this documentation decision alone.

Current priority remains Rolling Autonomy / Content Orchestration and its acceptance, as defined in `docs/CURRENT_MILESTONE.md`. Before development, review current code, UI rewrite requirements, licenses and real supported API operations; set small vertical slices and seek explicit milestone approval. Do not pause current Content Run -> Review work to implement these future integrations.

Do not modify the fixed private AI creator STILL ComfyUI workflow or dynamic-graph restrictions as part of this decision.
