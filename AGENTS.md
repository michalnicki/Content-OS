# AGENTS.md — Content OS

This file is the project constitution for agents. Keep it short and stable.
Do not duplicate changing feature layouts, screen specs, milestone details or historical implementation notes here.

## Precedence and source of truth

For substantial work, use this order:
1. the user's latest explicit decision;
2. this file for project-wide invariants and workflow rules;
3. `docs/CURRENT_MILESTONE.md` for active scope and acceptance;
4. domain contracts for the area being changed;
5. UI rewrite documents for frontend presentation/interaction.

Historical or superseded documents may provide context but must not override newer canonical contracts.

Read only the canonical material needed for the task:
- always inspect the relevant active-scope section of `docs/CURRENT_MILESTONE.md`;
- product/architecture changes: consult `docs/PRODUCT_CONTRACT.md` and/or `docs/EXECUTION_PLAN.md` only when they materially govern the change;
- campaign/marketing architecture: `docs/MARKETING_OS_NORTH_STAR.md`;
- commercial auth/providers/tenancy: `docs/COMMERCIAL_ARCHITECTURE.md`;
- paid acquisition: `docs/ADS_CONTROL_PLANE.md`;
- UI rewrite implementation: the relevant section of `docs/ui/UI_REWRITE_SPEC_V2.md` plus the relevant screen reference are mandatory; use Agent Contract / Implementation Plan / Acceptance Checklist only when the task or ambiguity requires them;
- Codex execution: consult `docs/CODEX_WORKFLOW.md` for branching/checkpoint/validation rules.

Do not bulk-read unrelated project documentation "for completeness".

## Branching and durable coordination

- `main` = stable only.
- `dev` = integration branch.
- Use one feature branch per substantial implementation task.
- Do not work directly on `main`.
- Before implementation, create/push the feature branch so parallel collaborators can see the occupied scope.
- GitHub is the durable coordination boundary. Local/cloud-only work is not considered safely handed off.
- After each healthy checkpoint: targeted validation -> commit -> push -> verify remote -> continue.
- Never wait until the end of a long Codex session to push all work.

## Freshness gate before agent/Codex handoff

Immediately before launching substantial implementation:
1. fetch current `dev`;
2. inspect recent merged/open PRs and relevant branches/commits;
3. compare them with the prepared task scope;
4. detect overlap, superseded work or changed assumptions;
5. revise or cancel the task before launch if repository truth changed.

Do not launch an old prepared prompt purely from conversation memory.

## Scope freeze

Once implementation starts, approved scope is frozen.

Do not:
- add adjacent improvements;
- refactor unrelated systems;
- implement "while we are here" ideas;
- create parallel models/engines/state paths when an existing canonical one can be extended.

Implement an additional issue only if it:
- blocks the requested task;
- creates security/data-loss risk;
- or is required for correctness of the current change.

If a normal task grows beyond roughly 500–700 changed lines or 8–10 files, stop and verify scope before continuing.

## Milestone discipline

The active milestone in `docs/CURRENT_MILESTONE.md` controls product/engineering priority.

For work outside the active milestone:
- label it **OUTSIDE CURRENT MILESTONE**;
- explain where it sits in the approved sequence and the concrete rework/risk;
- require a separate explicit user confirmation before implementation.

Before that confirmation, discussion and backlog documentation are allowed; implementation writes are not.

## Core product invariants

Never bypass or silently alter:
- Human Review as the normal approval boundary;
- publishing safety and provider write restrictions;
- workspace/profile isolation;
- identity/provenance rules;
- idempotency/reconciliation for external writes;
- existing canonical models/services when they can be extended instead.

Durable workflow state belongs in backend models/services, not browser-only state.

Long-running work belongs in canonical ContentSession/PipelineJob orchestration.

Default external publishing/Ads writes remain OFF until explicit E2E validation and policy allow them.

## UI rewrite invariants

For current UI decisions, `docs/ui/UI_REWRITE_SPEC_V2.md` and the relevant screen reference are canonical.
Do not copy changing navigation, palette or screen composition into this file.

Binding UI rules:
- Codex/agents implement the approved direction; they do not redesign it;
- no new global override layer;
- new screens own their presentation cleanly;
- normal operators see product state, decisions and outcomes;
- raw IDs/enums/provider payloads/logs belong in Advanced/Developer unless required to unblock the operator;
- Human Review remains explicit; no swipe/gesture-only approval flow;
- desktop and mobile are first-class;
- loading/working/empty/blocked/error states must be deliberate;
- rendered behavior matters more than source-code appearance.

When modifying UI:
1. start the app;
2. inspect the actual rendered screen;
3. verify >=1440px desktop and ~390px mobile;
4. verify no horizontal overflow or duplicate navigation;
5. verify relevant interaction states;
6. verify browser console;
7. capture screenshots before declaring visual completion.

## CI and debugging

CI is validation, not the primary debugger.

Preferred sequence:
1. reproduce locally or with the closest targeted check;
2. read the exact failure;
3. identify root cause;
4. inspect the full affected assumption class;
5. make one coherent fix;
6. run relevant local checks;
7. push;
8. use CI as final validation.

After two similar CI failures, stop patching one symptom at a time and perform a root-cause sweep.

After intentional UI/architecture changes, classify failures:
- product bug -> fix product code;
- stale test asserting intentionally removed UI -> update the test.

Never restore obsolete UI only to satisfy an old smoke test.

## Local vs cloud

Cloud preview must not assume local RTX, ComfyUI, LM Studio, private Drive tokens, Meta/TikTok credentials or the local media archive.

Cloud defaults use safe preview/mocks/empty states with autonomy, autopublish and external paid writes disabled.

Local Windows remains the production environment for GPU/provider/workstation acceptance.

## Fixed ComfyUI rule

The current STILL generation line uses one approved fixed ComfyUI workflow.

Do not:
- redesign the graph;
- dynamically choose arbitrary workflows;
- build graphs from LLM output;
- silently change workflow topology.

Prompt Agent may substitute only approved prompt/negative/seed/prefix fields.
Future video lines require separately approved fixed workflows.

## Commercial SaaS rules

Normal customers must not be required to create Meta Developer apps or paste App ID/App Secret for ordinary OAuth.

Canonical commercial isolation:
User -> Workspace -> WorkspaceMember -> Profile -> ProviderConnection.

Never merge provider permissions, Brand Brain, analytics or policy merely because content can be reused.

## Creative Engine rules

Commercial campaign graphics use:
Brief -> Copy -> Creative Direction -> Layout Recipe -> Assets -> Deterministic Brand Composition -> Render -> Creative QA -> Review.

Critical copy, logo, prices and CTA should be deterministic where possible.
Generative models may create/edit assets but are not the default final layout renderer.
BrandKit/Creative DNA constrain composition.
Do not adopt a model/provider as a commercial default without license review.

## Marketing OS architecture

Canonical hierarchy:
Workspace -> Campaign -> ContentItem -> PublicationVariant -> Destination.

Production is execution/artifact history, not a parallel parent hierarchy.

Cross-profile reuse is same-Workspace only, isolated by default and permissioned.
Never use reuse to merge analytics, publishing permissions, ProviderConnections, Brand Brain or profile policy.

Do not build one monolithic unbounded marketing agent.
Use specialized auditable modules.

Commercial Creative Studio, Video Studio and Private Creator Studio remain separate modules sharing core infrastructure.

Video Studio must preserve an editable structured timeline; AI edits the same project rather than defaulting to opaque final MP4 generation.

Stock/generated media must preserve provenance/licensing.

LAW/SAFETY is a hard block.
Confirmed destination policy violations block external writes.
Policy uncertainty requires explicit audited acknowledgement for the exact content version/destination before publish.

## Validation and completion

Run the smallest relevant targeted checks during implementation.

Before completion:
- `bash scripts/codex_check.sh`;
- for UI: `bash scripts/codex_preview.sh` and the relevant browser/UI smoke;
- backend: targeted domain/API tests;
- rendered desktop/mobile verification where applicable.

Completion requires:
- requested behavior implemented;
- relevant tests pass;
- browser/API smoke passes where applicable;
- CI green when required;
- branch is mergeable;
- no known blocker is hidden;
- unrelated findings are recorded as follow-ups.

Do not claim completion merely because code was written.
