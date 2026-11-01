# Content OS — Codex task queue

Updated: 2026-10-31
Purpose: low-token execution queue for Codex Cloud.

## Default Codex model policy

Use the cheapest capable model first.

- C0 preview fixtures: GPT-5.6 Terra, Medium
- C1 tenancy foundation: GPT-5.6 Sol, Medium
- C2 ProviderConnection + fake OAuth: GPT-5.6 Sol, Medium
- C3 onboarding UI: GPT-5.6 Terra, Medium
- C4 Meta adapter preparation: GPT-5.6 Sol, Medium
- Escalate to High only after a concrete failure/reason.
- Use Astra only for a genuinely hard architectural/debugging blocker.

Do not paste the full project history into Codex. AGENTS.md + linked docs are the context.

## Task 1 — C0 preview fixtures

GitHub issue: #5

Recommended model:
GPT-5.6 Terra / Medium / Standard

Prompt:

Read AGENTS.md and GitHub issue #5.

Implement the issue completely on a feature branch from dev.

Do not use any private local media, Drive tokens, ComfyUI, LM Studio or Meta credentials.

The Render preview must become useful on its own: seed deterministic repository-safe fixture media and matching Review, Calendar, Analytics and Ads data.

Keep demo/preview data clearly isolated from production data and add one-command reset/reseed.

Extend Chromium smoke so it verifies at least one real preview image renders on desktop and mobile.

Do not redesign unrelated screens.

Run the required checks from AGENTS.md and finish with:
- branch name,
- key files changed,
- tests run,
- what was visually verified,
- anything still requiring local validation.

## Task 2 — C1 workspace / tenancy

GitHub issue: #6

Recommended model:
GPT-5.6 Sol / Medium / Standard

Prompt:

Read AGENTS.md, docs/COMMERCIAL_ARCHITECTURE.md and GitHub issue #6.

Implement the workspace/tenant domain foundation on a feature branch from dev.

Preserve current single-user behavior by migrating existing data into one default workspace.

Prioritize data isolation and backwards compatibility over UI polish.

Do not add a third-party auth provider yet. Use deterministic fake identity in CI/preview.

Add tests proving workspace A cannot read or mutate workspace B data through the new scoped service/query layer.

Do not refactor unrelated business logic.

Run all required checks and report only concrete results and remaining external gates.

## Task 3 — C2 ProviderConnection / fake OAuth

GitHub issue: #7

Recommended model:
GPT-5.6 Sol / Medium / Standard

Prompt:

Read AGENTS.md, docs/COMMERCIAL_ARCHITECTURE.md and GitHub issue #7.

Implement ProviderConnection and the provider/OAuth abstraction on a feature branch from dev.

Normal customers must never see App ID or App Secret.

Implement a deterministic fake provider for CI/Render preview, including connect, callback, disconnect, reconnect/error and capability states.

Capabilities:
analytics
publish
ads_read
ads_write

Keep secret/token material server-side. Browser responses may expose status/capabilities but never credentials.

Do not implement real Meta token exchange yet.

Run backend tests and browser smoke for any UI changes.

## Task 4 — C3 commercial onboarding

GitHub issue: #8

Recommended model:
GPT-5.6 Terra / Medium / Standard

Prompt:

Read AGENTS.md, docs/COMMERCIAL_ARCHITECTURE.md and GitHub issue #8.

Build the first-run commercial onboarding flow on a feature branch from dev.

Use the fake provider from C2.

Target UX:
Create/select workspace -> create profile -> choose profile type -> choose capabilities -> Connect Instagram/Facebook/Ads -> readiness -> dashboard.

No developer credentials, OAuth scopes or technical provider configuration should be shown to a normal customer.

Reuse the current design system. Verify desktop 1440 and mobile 390 in Chromium.

Do not redesign Review/Calendar/Library/Analytics unless onboarding requires a minimal integration point.

## Task 5 — C4 Meta adapter preparation

GitHub issue: #9

Recommended model:
GPT-5.6 Sol / Medium / Standard

Prompt:

Read AGENTS.md, docs/COMMERCIAL_ARCHITECTURE.md and GitHub issue #9.

Prepare the Meta integration boundary without requiring real credentials.

Requirements:
- Instagram connection should target the current Instagram API with Instagram Login for professional Business/Creator accounts.
- Instagram-only onboarding must not require a Facebook Page when the selected API flow does not require one.
- Facebook Page publishing is a separate capability/connection.
- Ads is a separate Meta capability/connection and must remain read-only/off in preview.
- implement secure OAuth state/callback interfaces compatible with the fake provider;
- map capabilities to provider permission requirements in code/docs;
- document App Review / Advanced Access / Business Verification gates.

Do not perform real token exchange and do not claim production Meta access is proven.

## Execution order

Run tasks sequentially:
C0 -> C1 -> C2 -> C3 -> C4

Reason:
C0 fixes preview usefulness immediately.
C1 prevents tenancy retrofit.
C2 creates the integration contract.
C3 builds UX on the fake provider.
C4 then maps the stable contract to Meta.

Do not start C4 before C2 is stable.

## Local gates after returning to workstation

Keep separate from the cloud queue:
- real local photos/Drive source;
- ComfyUI STILL workflow JSON;
- RTX 5080 generation E2E;
- MASTER FACE QA calibration;
- LM Studio/Comfy VRAM handoff;
- real Meta OAuth credentials;
- real IG/FB publish;
- real Ads account read/write.


## Task 6 — C5 Creative Engine foundation

GitHub issue: #12

Recommended model:
GPT-5.6 Sol / Medium / Standard

Prompt:

Read AGENTS.md, docs/COMMERCIAL_ARCHITECTURE.md, docs/EXECUTION_PLAN.md and GitHub issue #12.

Implement the first Creative Engine foundation on a feature branch from dev.

This is NOT a prompt-to-image feature.

Required architecture:
Brief -> Copy -> Creative Direction -> Layout Recipe -> Asset Resolution -> Deterministic Typography/Brand Composition -> Render -> Creative QA -> Review.

Implement:
- BrandKit;
- Creative DNA;
- CreativeBrief;
- CreativeDirection;
- LayoutFamily / LayoutRecipe;
- CreativeSpec;
- CreativeVariant;
- CreativeRender;
- CreativeQAResult.

Use repository-safe demo brand/assets.

Renderer:
- evaluate Fabric.js first;
- preserve editable structured layout representation;
- deterministic text/logo rendering;
- support 1:1, 4:5 and 9:16;
- provide a headless/server render path suitable for automation.

Do not:
- generate final campaign graphics as one opaque AI image;
- bake critical copy into generative imagery when deterministic text rendering is available;
- require ComfyUI/RTX for this milestone;
- add a model/provider whose commercial license has not been checked;
- redesign unrelated product screens.

Creative QA must cover at least:
- hierarchy;
- contrast;
- margins/safe zones;
- overflow;
- typography consistency;
- logo rules;
- CTA visibility;
- brand colors/fonts;
- generic AI/slop indicators.

Integrate rendered variants into Review so the operator can compare/select them.

Verify:
- at least three coherent variants from one brief;
- 1:1, 4:5 and 9:16 outputs;
- editable structured spec remains persisted;
- intentional Brand QA failures are detected;
- browser smoke desktop/mobile;
- no console errors.

Do not merge automatically.
