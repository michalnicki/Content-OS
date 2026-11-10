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


## Agent execution discipline — binding rules

These rules govern how ChatGPT, Codex and other coding agents execute ordinary Content OS engineering work.

### Model selection

Default for routine implementation/debugging:
- GPT-5.6 Sol
- Medium reasoning

This default covers:
- feature implementation
- bug fixing
- UI/API work
- tests
- PR cleanup
- normal refactors
- integration fixes

Escalate to GPT-5.6 Sol High only when there is a concrete technical reason such as:
- difficult cross-system race condition
- complex data migration
- security/tenancy issue requiring deeper reasoning
- failure spanning multiple subsystems after normal diagnosis
- genuinely hard architectural trade-off

Use a higher model family only for a materially different class of problem, such as major new architecture, unusually difficult algorithmic/research work, or broad competing-architecture evaluation.

Do not escalate because:
- the task is important
- CI is red
- a previous agent made mistakes
- the PR is large
- a stronger model feels safer

If escalation is recommended, state the concrete blocker first.

### Scope freeze

Once implementation starts, the approved scope is frozen.

Do not automatically:
- add adjacent improvements
- refactor unrelated code
- implement “while we are here” ideas
- create parallel models/engines/state paths

If a separate issue is discovered:
- record it as FOUND / follow-up
- finish the current task first

Implement it immediately only if it:
- blocks the requested task
- creates security/data-loss risk
- is necessary to keep the changed code correct

A later explicit user decision may expand or replace scope.

### Change-size alarm

For normal tasks, trigger a scope review when the diff grows beyond roughly:
- 500–700 net changed lines, or
- 8–10 files

Before continuing, verify:
1. every changed file is necessary for the original task
2. scope has not silently expanded
3. the work should not be split into separate PRs
4. replaced code is being removed instead of duplicated

This is an alarm, not an absolute prohibition.

### CI is validation, not the debugger

Do not use GitHub Actions as the primary debugging loop.

Expected flow:
1. reproduce locally or with the closest available test
2. identify root cause
3. audit the whole affected class of assumptions
4. make one coherent fix
5. run the relevant local checks
6. push
7. use CI as final validation

After two CI failures from the same class of problem:
- stop fixing one failure at a time
- perform a full root-cause sweep of the affected subsystem/test
- audit all related selectors/routes/contracts before another push

Avoid:
fix -> push -> wait for CI -> fix next selector -> push again.

### UI/test classification after intentional redesign

For each failure, classify it before changing code.

PRODUCT BUG:
- runtime exception
- broken route
- required feature inaccessible
- wrong state
- unintended HTTP failure
- tenant isolation regression
- Review/publish safety regression

STALE TEST ASSUMPTION:
- test clicks a control intentionally removed/hidden
- unfinished module moved behind Developer View
- mobile secondary destination moved behind More
- progressive disclosure replaced permanently visible technical UI

Fix product bugs in product code.
Fix stale assumptions in tests.
Do not restore obsolete UI merely to satisfy old smoke tests.

### CI waiting / polling

If the agent has finished implementation and local validation, and the only remaining step is an external CI run:
- do not sit in a polling loop waiting for CI to finish,
- do not spend tokens repeatedly checking unchanged CI state,
- push once and stop with a concise status such as: `CI running; no further local action is available until it completes.`

Exception:
- if the user explicitly asks the agent to monitor CI until completion,
- or if immediate CI feedback is required to continue the same debugging task.

Do not claim the task is fully complete or merge-ready while required CI is still running.

### Completion discipline

A task is not complete because a patch exists.

Before declaring completion:
- compile passes
- JS syntax passes where applicable
- relevant unit tests pass
- relevant browser/API smoke passes
- branch is mergeable with its base
- updater/tenant/Review/publish invariants touched by the task are preserved
- follow-up findings are separated from current scope

When handing work to another agent, provide only:
- repo/branch/PR
- exact goal
- frozen scope
- known failures
- safety invariants
- required tests
- explicit completion condition

Do not inflate the prompt with unrelated roadmap context.
