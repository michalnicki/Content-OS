# Content OS — commercial architecture

Updated: 2026-10-31
Status: binding direction for commercial product work

## Commercial product rule

A normal Content OS customer must NOT be required to:
- create a Meta Developer account,
- create their own Facebook/Instagram app,
- copy an App ID/App Secret,
- understand OAuth scopes,
- configure callbacks or webhooks manually.

Content OS owns and operates the provider applications. The customer connects accounts through normal OAuth / provider authorization.

A BYOK/developer-key mode may exist later for enterprise/self-hosted use, but it is not the default onboarding.

## Meta integration model

Content OS should own one production Meta application for the SaaS product and request only permissions actually required by enabled features.

Customer flow:
1. Click Connect Instagram / Connect Facebook / Connect Ads.
2. Redirect to Meta authorization.
3. Customer selects/grants the relevant professional account, Page, business or ad account.
4. OAuth callback returns to Content OS.
5. Content OS stores provider account identity and encrypted/secure token material server-side.
6. UI shows connection health, granted capabilities and reconnect requirements.

The customer never sees App Secret.

### Instagram

Prefer the current Instagram Login product for Instagram Professional accounts where it satisfies the feature:
- Business / Creator accounts;
- profile/media access;
- content publishing;
- later comments/messages/insights only if explicitly needed and approved.

Do not force a Facebook Page dependency into Instagram onboarding when the selected Meta flow does not require one.

### Facebook Pages

Facebook Page publishing remains a separate capability and may use the relevant Facebook Login / Facebook Login for Business permission chain.

Do not couple Instagram-only customers to Facebook Page publishing.

### Ads

Ads onboarding is separate from organic publishing.
Content OS Ads must request/manage only the minimum permissions required for:
- account discovery,
- read-only performance,
- later approved write operations.

External Ads writes remain OFF by default and subject to existing budget/action guardrails.

## Meta review reality

To serve accounts not owned/managed by the Content OS developer/business:
- the Content OS Meta app needs the appropriate Advanced Access;
- required permissions/use cases must pass App Review;
- Business Verification is expected for Advanced Access;
- review submissions require a working product flow and evidence/screencasts.

This is a vendor/platform requirement handled by Content OS as the SaaS provider, not by each customer.

## Multi-tenant requirement

Commercialization requires tenant isolation before broad external onboarding.

Target hierarchy:
User
-> Workspace
-> WorkspaceMember
-> Profile
-> ProviderConnection
-> external provider accounts / pages / ad accounts

Every durable business object must be attributable to a workspace directly or through Profile.

Before production multi-tenant launch:
- authenticated user identity;
- workspace membership / roles;
- workspace-scoped queries;
- secure secrets storage;
- audit logging;
- data deletion/disconnect flow;
- provider token refresh/revocation handling.

Do not retrofit tenancy after customer data is already mixed in production.

## Control plane vs workers

Commercial Content OS should separate:
- cloud control plane: auth, DB, planner, Review, Calendar, Analytics, Ads, integrations;
- workers: local or cloud execution for media-heavy/GPU jobs.

The current Windows/RTX installation is the first worker environment.

Long-term worker contract:
- worker registers to one workspace;
- polls/receives signed jobs;
- downloads/materializes only required inputs;
- executes approved fixed workflows;
- uploads result metadata/assets;
- never receives unrelated workspace secrets/data.

This permits a cloud SaaS UI without requiring every customer to expose their PC to the internet.

## Preview environment

Render preview is not production:
- separate SQLite database;
- no real customer provider credentials;
- no production publishing;
- no Ads writes;
- no local RTX/ComfyUI media.

Missing local photos in preview is expected unless explicit preview fixtures are seeded.

## Commercial onboarding UX target

First-run wizard:
1. Create workspace.
2. Create/select content profile.
3. Choose profile type: creator / brand / personal / agency-client.
4. Connect optional sources (Drive/local worker).
5. Connect social accounts with OAuth buttons.
6. Select requested capabilities:
   - analytics only,
   - publishing,
   - ads read-only,
   - ads management.
7. Run readiness check.
8. Enter Review/dashboard.

Developer credentials must not appear in this flow.

## Near-term implementation order

C0. Preview/demo fixtures so cloud UI can be reviewed without private data.
C1. Workspace/auth/tenant domain foundation.
C2. ProviderConnection abstraction + OAuth state/callback/token lifecycle interfaces, using fake provider in CI.
C3. Commercial connection wizard UI.
C4. Meta Instagram OAuth implementation and App Review preparation.
C5. Facebook Page OAuth implementation.
C6. Meta Ads read-only connection.
C7. Only after proven read-only + approval flow: Ads write connector.
C8. Billing/plan entitlements after core onboarding is stable.

## Local-only work remains separate

Do not block cloud-safe SaaS work on:
- ComfyUI API JSON;
- RTX 5080;
- MASTER FACE QA;
- LM Studio handoff;
- real local media throughput.

Those remain local E2E gates for the AI creator production worker.


## Commercial Creative Engine

Campaign graphics are a first-class commercial capability, but Content OS must not default to one-shot prompt -> flattened AI image generation.

Binding production flow:
Brief -> Copy -> Creative Direction -> Layout Recipe -> Asset Resolution / Generation -> Typography + Brand Composition -> Render -> Creative QA -> Human Review -> Publish / Ads.

### Core rule

Generative image models are allowed to create or edit visual assets, backgrounds, product scenes, mockups or supporting artwork.

Critical campaign copy must remain structured and deterministically rendered whenever practical:
- headline;
- price / promotion;
- dates;
- CTA;
- disclaimer;
- logo;
- brand marks.

The final creative is composed from editable layers/specification, not treated as an opaque image blob.

### Domain model direction

Creative Engine should evolve around:
- BrandKit;
- CreativeBrief;
- CreativeDirection;
- LayoutFamily;
- LayoutRecipe;
- CreativeSpec;
- CreativeVariant;
- CreativeRender;
- CreativeQAResult.

### Brand Kit / Creative DNA

A BrandKit should include:
- logo variants and safe-area rules;
- fonts and hierarchy;
- colors;
- spacing/grid rules;
- CTA treatment;
- preferred image/crop rules;
- visual do/don't rules;
- brand-specific Creative DNA describing composition, photography and anti-patterns.

Creative DNA is not only a formal brandbook. It also captures repeated visual decisions that make outputs feel like the same brand.

### Layout families

Do not reduce the system to a small library of rigid Canva-style templates.

Use rule-based layout families such as:
- editorial hero;
- promotional offer;
- product spotlight;
- testimonial;
- quote;
- comparison;
- feature grid;
- before / after;
- announcement / event;
- statistics / data;
- carousel cover.

Each family may generate many variants while preserving hierarchy and brand constraints.

### Renderer

Evaluate Fabric.js as the preferred first composition engine because it supports layered editable scenes and JSON-like representation.

Alternative renderers such as Konva are acceptable only when a concrete technical requirement justifies the change.

The renderer must support:
- deterministic typography;
- exact brand fonts/colors;
- masks/crops;
- logos and safe zones;
- editable layer/spec representation;
- format variants including 1:1, 4:5 and 9:16;
- headless/server rendering for automation.

### Generative asset boundary

Image generation/editing is a submodule behind an adapter boundary.

Candidate backends may include:
- local ComfyUI workflows;
- Qwen-Image-class models;
- FLUX-class models;
- future cloud generation providers.

Every model/provider must pass commercial-license review before becoming a production default.

### Anti-slop / Creative QA

Creative QA should score at least:
- information hierarchy;
- contrast;
- margins and safe areas;
- text overflow;
- typography consistency;
- logo treatment;
- CTA visibility;
- composition balance;
- brand compliance;
- generic AI-look signals and image artifacts.

AI-look detection is a final QA layer, not the primary design method.

### Commercial UX target

A customer should be able to request a campaign such as:
"Black Friday campaign for these three products"

Content OS should combine:
- BrandKit / Creative DNA;
- existing media;
- product information;
- prior winning creatives;
- Ads/organic performance;
- campaign objective;
- offer constraints.

The system can then generate multiple coherent creative directions and size variants while preserving one recognizable brand system.

Human Review remains available before any creative is published or used in paid acquisition.
