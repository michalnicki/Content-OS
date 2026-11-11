# AGENTS.md — Content OS

## Mission

Content OS is the control plane for an autonomous marketing operating system.
The commercial North Star is Campaign-driven SMM automation for a solo operator or small team. The private AI creator/modelka workflow is a separate operator-only vertical, not the default commercial product.

Canonical commercial flow:
Brief -> Research -> Strategy -> Funnel -> Concepts -> Scripts -> Production -> Quality -> Review -> Creative/Video assembly -> Publish / Ads -> Analytics / Revenue -> Strategy feedback.

Read before substantial work:
- docs/CURRENT_MILESTONE.md — active milestone, current goal and implementation order
- docs/PRODUCT_CONTRACT.md
- docs/MARKETING_OS_NORTH_STAR.md for Campaign Core, product module boundaries, Video Studio and long-term autonomous SMM direction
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

## Milestone discipline — binding rule

The currently approved milestone is the highest-priority planning instruction for product and engineering work.

Binding rules:
- Milestone scope takes precedence over attractive new ideas, modules, experiments and future opportunities.
- Any request or idea outside the active milestone must be explicitly labeled **OUTSIDE CURRENT MILESTONE** before discussing it.
- Do not automatically propose a new milestone, implementation plan, PR, branch or immediate solution for out-of-scope ideas.
- When an out-of-scope idea is valuable, record it only as future/backlog context if useful, then return to the active milestone.
- If the active milestone still has unresolved fundamental workflow, reliability, state-model, UX or provider-E2E issues, those issues take precedence over new feature development.
- Do not agree to scope expansion merely because it is technically feasible.
- Before suggesting implementation, ask: "Does this directly advance the active milestone acceptance criteria?" If not, do not present it as next work.
- A user explicitly changing or approving a new milestone is required before milestone scope changes.

This rule is intentionally repeated in the active milestone document and must be treated as a product-governance constraint, not a stylistic preference.

### Mandatory two-step gate for out-of-milestone implementation

An instruction such as "start building X", "implement X", "make a branch for X", "do the groundwork for X" or similar is **not sufficient authorization** when X is outside the currently active milestone.

Before ANY implementation/tool write for out-of-milestone work, the assistant/agent MUST:

1. stop;
2. state explicitly: **OUTSIDE CURRENT MILESTONE**;
3. name the currently active milestone and show where the requested work sits in the approved sequence;
4. explain the concrete risk of starting early, especially unstable contracts, rework, wasted engineering time/tokens, duplicated architecture or invalidated migrations/models;
5. ask for a separate explicit confirmation that the user intentionally wants to change/override the active milestone.

Only after that second, explicit confirmation may implementation begin.

Until the confirmation is received, the following are prohibited for out-of-milestone work:
- creating branches;
- creating or updating code files;
- schema/model/migration changes;
- creating implementation PRs;
- writing tests for future implementation;
- "safe groundwork", "foundations", "scaffolding", "low-dependency prep" or similar semantic workarounds;
- merging future-milestone code into any branch.

Allowed before confirmation:
- discuss the idea;
- compare it with the roadmap;
- document it as FUTURE/PROPOSED;
- identify dependencies and unknowns;
- prepare a non-executable plan.

If there is any doubt whether work belongs to the active milestone, default to **do not implement** and ask for milestone-change confirmation.

This gate overrides ordinary "execute the user's latest request" behavior for project implementation tasks.

## Product priorities

Near-term execution follows docs/EXECUTION_PLAN.md. Long-term commercial priorities are:
1. Campaign Core and autonomous SMM orchestration.
2. Review quality and operator UX.
3. Brand Brain + Commercial Creative Studio.
4. Editable Video Studio / NLE with AI rough-cut operations.
5. Publishing, Analytics, Funnel learning and Ads control plane.
6. Media sourcing: Library + stock + generation + hybrid production.
7. Future Web/Landing Page Studio.

The private AI creator/modelka STILL pipeline remains a separate local/internal validation track and must not dictate ordinary customer UX.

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

### UI Rewrite V2 — precedence rule

For UI rewrite work, read these files before modifying frontend presentation:
- `docs/ui/UI_REWRITE_SPEC_V2.md`
- `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`
- `docs/ui/UI_REFERENCE_MANIFEST.md`
- `docs/ui/UI_IMPLEMENTATION_PLAN.md`
- `docs/ui/UI_ACCEPTANCE_CHECKLIST.md`

These documents contain later explicit product decisions and supersede older UI-only guidance where they conflict, including the previous Tinder/swipe Review interaction and older navigation/visual-layout assumptions.

They do NOT supersede Human Review as the approval boundary, publishing safety, tenant/profile isolation, provider write restrictions, provenance/identity rules, or canonical backend architecture.

During this rewrite Codex is an implementer, not a product designer. Approved screen direction is frozen. Do not substitute layouts, reintroduce rejected variants, hardcode the mockup palette, add adjacent dashboards/cards, or create another CSS override layer.

Review remains the primary human approval boundary.

Current UI information architecture, screen composition, theme direction and migration rules are canonical in `docs/ui/UI_REWRITE_SPEC_V2.md` and related screen reference files. Do not duplicate or reinterpret those details here.

General UI invariants:
- modern commercial creative-production product;
- media-first where the task is media-heavy;
- persistent loading / waiting / blocked / error / ready states;
- no blank screens that leave the operator guessing;
- normal operators see product decisions and outcomes, while raw diagnostics stay in Advanced/Developer surfaces.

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

## Codex handoff freshness gate — binding rule

Content OS is edited by multiple people/agents. A prepared Codex prompt can become stale even if it was correct when written.

Immediately before telling the user to launch any substantial Codex implementation task, the assistant/agent MUST:
1. fetch the current `dev` head;
2. inspect recent merged/open PRs and commits relevant to the task;
3. compare them against the prepared prompt scope;
4. detect whether any requested checkpoint was already implemented, changed, superseded or conflicts with new work;
5. revise or invalidate the prompt before launch when repository state changed materially.

Do not tell the user to launch a previously prepared implementation prompt based only on earlier conversation state.

If another collaborator merged overlapping work after the prompt was prepared, treat the repository as source of truth:
- do not reimplement the merged scope;
- preserve only genuinely unique local work after comparison;
- rebase/reconcile the remaining task around current `dev`;
- update checkpoint order and acceptance accordingly.

This freshness gate happens **immediately before launch**, not only when the prompt is first authored.

## Codex checkpoint persistence — binding rule

Codex usage is limited and a session can stop immediately when the usage limit is reached. Therefore GitHub is the durable checkpoint boundary for substantial multi-step work.

For any task with multiple implementation checkpoints:
1. finish one checkpoint;
2. run the smallest relevant local validation for that checkpoint;
3. commit the coherent checkpoint;
4. **push the branch immediately**;
5. verify the pushed branch contains the checkpoint;
6. only then continue to the next checkpoint.

Do not wait until the end of a long Codex session to push all work.

If the next checkpoint begins, the previous checkpoint must already exist on GitHub unless a concrete connectivity/tool failure prevents pushing. In that case stop and report the persistence blocker instead of continuing to accumulate unpushed work.

If the usage limit interrupts work:
- do not reset/discard/regenerate the workspace;
- inspect local commits and working tree first;
- push all completed coherent commits immediately when access resumes;
- preserve interrupted work with a clearly labelled WIP commit when necessary before continuing.

This rule applies to UI waves, backend milestones, integrations, migrations and other substantial Content OS tasks.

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


## Marketing OS architecture rules

Read docs/MARKETING_OS_NORTH_STAR.md before changing campaign orchestration, research/strategy, production, video, paid media, BrandKit or future web generation.

Binding rules:
- Canonical hierarchy: Workspace -> Campaign -> ContentItem -> PublicationVariant -> Destination.
- Production is process/execution/artifact history, not a parallel parent hierarchy.
- Cross-profile reuse is same-Workspace only, isolated by default, opt-in and permissioned through explicit profile relationships. Never use reuse to merge analytics, publishing permissions, ProviderConnections/accounts, profile Brand Brain, or profile policy/settings. No cross-workspace reuse for now.
- Do not build one monolithic unbounded marketing agent. Use specialized auditable modules.
- Human Review remains the primary approval gate for material decisions.
- Commercial Creative Studio, Video Studio and Private Creator Studio are separate modules sharing core infrastructure.
- Creator-specific/private content and monetization logic must not leak into standard customer onboarding or commercial defaults.
- Video Studio must preserve an editable structured VideoProject/timeline. AI edits the same timeline as the user; do not default to opaque generated MP4 output.
- Captions are editable timeline objects, not permanently burned in during AI rough cut.
- Production must support Library, record/upload, licensed stock, generation and hybrid sourcing.
- Scene-level QA/replacement is preferred over rebuilding accepted portions of a video.
- Stock/generated media must preserve provenance and licensing metadata.
- Funnel/Ads logic must be objective-aware and use existing budget/policy guardrails.
- Performance learning must retain campaign context, creative variables, funnel stage, conversions/revenue and Review feedback.
- Future website/landing-page creation must reuse Campaign + Brand Brain rather than becoming a disconnected builder.

Compliance and precision boundaries:
- LAW / SAFETY is a hard block with no override.
- A confirmed destination platform-policy violation blocks the Content OS external write with no override; confirmed Ads violations are never submitted. Draft/edit/export may remain available where appropriate.
- Platform-policy uncertainty/risk requires an explicit audited acknowledgement for the exact content version and Destination; recheck the final assets/copy/metadata/Destination immediately before publish.
- Precision Image Editing is a separate asset-level module. It does not alter the fixed modelka STILL workflow, the current ComfyUI contract or Commercial Creative Studio's deterministic composition role.
- Every precision edit creates a new Asset/AssetRevision with parent, instruction, mask/reference inputs, workflow/tool/version, provenance and QA. Named models/tools remain candidates until explicitly approved and license-checked.
