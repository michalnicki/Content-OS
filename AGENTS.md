# AGENTS.md — Content OS

## Mission

Content OS is the control plane for an autonomous content-production business.
The primary business vertical is the AI creator profile ("modelka"). General social-media features should remain reusable, but product decisions must not reduce the AI creator workflow to a generic scheduler.

Canonical flow:
Research -> Strategy -> Plan -> Creative Plan -> Media / Generation -> Quality -> Review -> Schedule -> Publish -> Analytics / Revenue -> Strategy feedback.

Read before substantial work:
- docs/PRODUCT_CONTRACT.md
- docs/EXECUTION_PLAN.md
- docs/COMMERCIAL_ARCHITECTURE.md when touching onboarding, auth, providers, tenancy or commercialization
- docs/UI_PRODUCT_PLAN.md when touching UI
- docs/ADS_CONTROL_PLANE.md when touching paid acquisition

## Source of truth and branching

- `main` = stable only.
- `dev` = integration branch.
- Create a feature branch from `dev` for each substantial task.
- Do not work directly on `main`.
- Keep changes small and cohesive. One logical change per commit when practical.
- Never rewrite unrelated parts of the app while solving a local problem.

## Product priorities

1. AI creator / modelka end-to-end STILL pipeline.
2. Review quality and operator UX.
3. Visual Calendar and Library.
4. Analytics: organic + trends + business/revenue + paid.
5. Ads control plane.
6. Visual references.
7. Video/I2V only after STILL is proven.

For the AI creator:
- language: English
- market: US-first / global
- operator timezone: Europe/Warsaw
- audience timezone: America/New_York
- current generated social tier: SFW_ACQUISITION
- current generation line: SFW only
- Reel is a declared capability but must remain production-gated until the dedicated video pipeline is proven.

## Fixed ComfyUI rule

Current STILL generation uses one approved fixed ComfyUI workflow.
Codex must not:
- redesign the graph,
- dynamically choose arbitrary workflows,
- build graphs from LLM output,
- silently change workflow topology.

Prompt Agent may substitute approved prompt/negative/seed/prefix fields only.

Future video pipelines may use one separately approved fixed workflow per production line.

## UI rules

Review is the primary human touchpoint.
Main navigation:
- Review
- Calendar
- Library
- Analytics
- Ads
- System

UI direction:
- dark graphite base
- pastel accents
- Soft Ember default
- modern creative-production tool, not cyberpunk / neon / glassmorphism AI slop
- media-first layouts
- persistent loading / waiting / error / ready states
- no blank screens that leave the operator guessing

When modifying UI:
1. Start the app.
2. Verify the actual rendered page, not only source code.
3. Check desktop width >= 1440 px.
4. Check mobile width around 390 px.
5. Verify all main nav views.
6. Verify no duplicate desktop/mobile navigation.
7. Verify theme switcher.
8. Verify browser console has no startup errors.
9. Capture screenshots before declaring visual work complete.

Avoid broad search/replace across CSS or JS.
Prefer scoped changes and dedicated components/stylesheets.

## Backend rules

Backend should be powerful but deterministic and auditable.

- Durable state belongs in DB models, not browser state.
- Long-running work belongs in ContentSession / PipelineJob.
- External publishing and Ads writes require idempotency or reconciliation.
- Default external writes OFF until explicit E2E validation.
- Never silently raise budget limits.
- Every paid action must be auditable.
- Keep SQLite until concurrency justifies PostgreSQL.
- Preserve existing API compatibility unless migration is explicit.

## Safety / paid acquisition

For modelka paid acquisition, organic SFW does not automatically mean ad-safe.
Current automatic paid candidacy:
- STANDARD
- SFW_ACQUISITION

Blocked from automatic paid candidacy:
- TEASER
- SUBSCRIBER
- PPV
- CUSTOM

Platform review remains authoritative even after Content OS policy gate.

## Local vs cloud

Cloud/Codex preview must not assume:
- local RTX 5080
- local ComfyUI
- local LM Studio
- private Google Drive tokens
- Meta/TikTok credentials
- local media archive

Cloud preview should use:
- SQLite preview DB
- autonomy OFF
- autopublish OFF
- external Ads writes OFF
- mocks / empty-state UI where integrations are unavailable

Local Windows remains the production environment for:
- ComfyUI
- local models
- large media archive
- final GPU E2E tests

## Required validation before finishing

Run:
```bash
bash scripts/codex_check.sh
```

For backend changes, also run targeted tests for the changed domain.

For UI changes, additionally run:
```bash
bash scripts/codex_preview.sh
```
and inspect the app in browser at port 8000.

A task is not complete merely because:
- Python compiles,
- JS syntax passes,
- CI is green.

Visual work requires rendered verification.

## Definition of done

A change is complete only when:
- implementation is scoped,
- automated checks pass,
- relevant API smoke passes,
- UI changes were rendered and inspected,
- no secrets were added,
- docs are updated if product behavior changed,
- the result is committed on a feature branch ready for review.

If a required local dependency is unavailable (ComfyUI, MASTER FACE, real platform account), stop at the integration boundary and state exactly what remains to be tested locally. Do not fake success.


## Commercial SaaS rules

Normal customers must not be required to create Meta Developer apps or paste App ID/App Secret.

Content OS owns provider applications and exposes ordinary OAuth connection UX:
- Connect Instagram
- Connect Facebook
- Connect Ads

Developer-key/BYOK mode is optional future enterprise/self-hosted functionality only.

Commercial work must preserve tenant isolation:
User -> Workspace -> WorkspaceMember -> Profile -> ProviderConnection.

Cloud-safe commercial development should proceed without blocking on local RTX/ComfyUI or real provider credentials. Use fake provider adapters in CI/preview until credentials and platform review are available.


## Creative Engine rules

Commercial campaign graphics must not default to one-shot AI image generation.

Required composition model:
Brief -> Copy -> Creative Direction -> Layout Recipe -> Assets -> Deterministic Typography/Brand Composition -> Render -> Creative QA -> Review.

Codex must preserve these rules:
- final campaign creatives are structured/editable layouts, not opaque prompt-generated images;
- logos, prices, CTA and critical copy should be rendered deterministically when possible;
- generative image models may produce/edit visual assets but are not the default final layout renderer;
- BrandKit and Creative DNA constrain typography, colors, spacing, imagery and prohibited styles;
- use rule-based layout families rather than only rigid templates;
- retain 1:1, 4:5 and 9:16 variant capability;
- Creative QA must include brand compliance and anti-slop checks;
- do not adopt a model/provider as a commercial default without checking its license;
- Fabric.js is the preferred first renderer candidate unless testing reveals a concrete blocker.

Do not dynamically invent arbitrary image-generation graphs for commercial graphics.
