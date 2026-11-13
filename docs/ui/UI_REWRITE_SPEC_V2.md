# Content OS UI Rewrite Specification V2

Updated: 2026-11-11  
Status: **APPROVED / CANONICAL FOR UI REWRITE**

## 0. Purpose and precedence

The current Content OS frontend accumulated multiple UI generations and CSS override layers. The rewrite is not another polish layer. It is a controlled replacement of the presentation system while preserving proven product/domain behavior underneath.

For UI layout, interaction, information hierarchy, navigation presentation and visual architecture, this document is the latest approved source of truth.

Where this document conflicts with older UI-specific guidance in:
- `docs/UI_PRODUCT_PLAN.md`,
- the UI section of `AGENTS.md`,
- UI interaction wording inside `docs/CURRENT_MILESTONE.md`,

the decisions in this document win because they are later explicit product decisions.

This document **does not override**:
- Human Review as the normal approval boundary,
- publishing safety and external-write restrictions,
- Workspace/Profile isolation,
- provider permissions,
- identity/provenance rules,
- canonical backend models and services,
- current milestone backend/orchestration contracts unless explicitly stated below.

### Explicit Review amendment

The old “Tinder/swipe” Review interaction is superseded. Review remains the human decision gate, but the approved interaction is a **focused preview + persistent queue**, not swipe cards, not a feed of quick approvals and not bulk approval.

## 1. Product-level UI principles

1. The frontend must feel like one commercial product, not stacked generations of dashboards.
2. Normal operators see product state and decisions, not implementation details.
3. Technical state belongs in Advanced/Developer surfaces unless it is required to unblock the operator.
4. Media-heavy tasks are media-first.
5. Accent color is used sparingly for selection and primary actions.
6. Avoid card spam. Containers exist only where they improve hierarchy or interaction.
7. No decorative “AI look”: no gratuitous neon, glow, glassmorphism or fake futuristic styling.
8. Every screen must have explicit loading, empty, working, blocked and error states where relevant.
9. Desktop and mobile are first-class. Mobile is not desktop squeezed narrower.
10. Visual references are normative for hierarchy and composition, not for placeholder content or final palette.

## 2. Theme and visual-system contract

### Current implementation is transitional

Phase 1 (foundations/AppShell) and Phase 2 (Command Center) establish the new UI architecture, hierarchy, responsive behavior, semantic tokens and screen ownership. They are **not the final visual finish of Content OS**.

A migrated screen may be structurally accepted before the entire product reaches the final art direction. This does not mean the current typography, iconography, control styling, surface treatment, shell refinement or overall visual polish is frozen.

The previously approved visual concepts remain normative for the target level of:
- composition and hierarchy;
- spacing and visual calm;
- product-grade typography;
- coherent iconography;
- premium control/surface treatment;
- density and visual rhythm;
- overall commercial-product finish.

The white/purple reference palette itself is **not** frozen. The final product does not need to literally copy those colors. However, the final application must converge toward the same level of visual coherence and product quality rather than stopping at a functional developer-tool appearance.

The final visual convergence round is therefore a substantive product phase, not a cosmetic recolor. It must reconcile migrated screens and AppShell into one finished visual language after structural migration is complete.

The palette is **not frozen** in this rewrite round. The generated references contain light, dark and purple-accent examples only to communicate structure.

Implementation requirements:
- use semantic theme tokens, never component-local hardcoded palette values;
- preserve a theme switcher architecture;
- do not make purple a product invariant;
- existing theme(s), including Soft Ember if retained, must be implemented through tokens;
- later theme selection must not require screen/layout rewrites.

Recommended semantic token families:

```text
surface.app
surface.panel
surface.raised
surface.hover
surface.selected
text.primary
text.secondary
text.muted
border.default
border.strong
action.primary
action.primary.hover
state.success
state.warning
state.danger
state.info
focus.ring
```

### Typography baseline

No normal product UI text below 12 px.

Suggested roles:
- 12 px: metadata / tertiary labels only;
- 13–14 px: controls, labels, secondary UI;
- 14–16 px: normal body/product text;
- 18–24 px: section/page hierarchy;
- 28 px+ only for true page/hero emphasis.

Components choose a typography role. They must not invent arbitrary font sizes locally.

### Interaction sizing

- desktop interactive controls should generally be at least 36 px tall;
- mobile primary interactive targets should generally reach ~44 px;
- visible focus states are required;
- icon-only controls require accessible labels/tooltips.

## 3. App shell and information architecture

### Primary operator destinations

- Command Center
- Review
- Calendar / Planner
- Library
- Analytics
- Brand

### Secondary destinations

- Integrations
- Settings

### Contextual destinations, not primary navigation

- Content Run detail
- individual integration detail
- asset/detail drawers or contextual detail surfaces
- Developer/Advanced diagnostics

Existing product areas not included in this selection round, including Ads or other future/legacy modules, must **not be deleted** or casually redesigned. Preserve their routes/capabilities and keep them reachable through the least disruptive existing/secondary path until a dedicated visual decision exists.

### Shell hierarchy

The shell must make this hierarchy obvious:

```text
Workspace
  -> Profile / Brand context
      -> Destination / page
          -> contextual object (run, asset, integration, etc.)
```

Avoid duplicating profile/brand controls in arbitrary feature toolbars.

## 4. Screen specifications

### 4.1 Command Center

Approved direction: **A + D**  
Reference: `references/selected/command-center-selected-A-D.jpg`

Purpose: primary entry point for expressing intent and then working with the resulting run/output space.

Required composition:
- prompt/command-first initial state;
- one obvious main instruction field;
- compact contextual controls for profile, model/output type or other immediately relevant choices;
- advanced controls are secondary/contextual;
- after a run starts or results exist, the main area can transition into a visual canvas/results workspace;
- active run state/progress must be visible, but not as a wall of KPI cards;
- real persisted backend state only, no decorative demo metrics.

Do not:
- turn Command Center into a generic analytics dashboard;
- expose raw job IDs/providers/logs in the normal view;
- recreate the old chain of manual tools.

#### Conversational strategy-advisor contract (approved amendment, 2026-11-13)

Command Center is a **conversation with a critical marketing and creative adviser**, not an imperative text field followed by a form. The adviser must help people who already have a precise brief and those who only have a goal or a vague idea. Neither the user's suggestion nor the assistant's proposal is assumed to be correct.

- **Conversation before execution:** understand intent, ask only material follow-up questions, co-develop a concept, offer grounded alternatives and produce an editable interpretation/brief. A request for ideas, trend research or critique must **not** create a Content Run, job, Post, Review candidate or external write.
- **Adviser, not sycophant:** proactively flag weak assumptions, likely low-impact tactics, unclear audience/goal, misleading claims, brand misfit, repetition, feasibility gaps and potential legal/platform-policy problems. Explain the specific risk, likely consequence and at least one better option. Do not merely repeat or validate the user's initial idea.
- **Grounded research:** when asked what is trending, likely to perform, or best now, use fresh scoped research where available (location, platform, audience and date), existing performance/Brand/Research data where actually verified, and link each material claim to evidence and its freshness. Separate observations, inference, forecasts and uncertainty. Never invent trends, statistics, campaign results or legal certainty when unavailable.
- **Risk-proportionate intervention:** clearly distinguish (a) subjective creative tradeoffs, (b) evidence-backed strategic concerns, (c) uncertain legal/policy risks needing clarification or review, and (d) confirmed legal/platform-policy violations that block downstream external writes. For (a)/(b), recommend alternatives but let the operator decide; for (c), require resolution or the existing audited acknowledgement policy before eligible operations; for (d), refuse or block the prohibited action. No hidden overriding of benign operator preferences.
- **Minimal clarifications:** infer safe defaults from the explicitly selected Workspace/Profile, Brand guidance and applicable approved policies. Ask a concise question only when missing information materially changes the recommendation, safety, scope or feasibility. Never silently select another profile, destination, provider write or identity.
- **Natural-language parameters:** number, medium, audience, destination, time frame and creative direction come primarily from the dialogue. Display extracted choices as editable confirmations/chips rather than requiring manual selection from many lists. Expose advanced technical controls only contextually; keep the fixed approved workflow/model restrictions.
- **Approval to execute:** distinguish `DISCUSS / RESEARCH / CHALLENGE / PROPOSE` from an explicit operator decision to `START CONTENT RUN`. Before execution show the resolved brief, correct destinations, counts, important assumptions, evidence/risks and expected Review outcome. Any unresolved blocker prevents submission. One confirmation must create at most one durable idempotent Content Run using the existing ContentSession/PipelineJob pipeline.
- **After creation:** show real persisted job/artifact/progress state and continue the same discussion for explanations or revisions without creating duplicate jobs. Review remains the explicit human approval boundary; drafting or strategic assent never means permission to publish.
- **Conversation durability:** dialogue, material clarifications, selected proposal, evidence references, warnings and final execution intent must be recoverable with the existing canonical Workspace/Profile-scoped run/context services (extend as needed, do **not** build a separate chat-owned job pipeline or browser-only source of truth).

**Acceptance examples:** (1) “What dish is trending?” elicits dated scoped research or an honest evidence gap, plus possible concepts, not immediate generation; (2) a demonstrably poor campaign gets a clear argument and stronger alternative without blind compliance; (3) a potentially unlawful giveaway or misleading promotion triggers jurisdiction/platform clarification and a compliant alternative, with confirmed violations blocking external writes; (4) “prepare 15 Polish dishes for Kulinarny” resolves output, copy, selected profile and Review destination in conversation and creates one run only after explicit start; (5) returning to an interrupted conversation does not lose agreed context or silently start a second job.

### 4.2 Library

Approved direction: **A + B**  
Reference: `references/selected/library-selected-A-B.jpg`

Purpose: visual browsing and management of media/content assets.

Required composition:
- visual grid is the default experience;
- large enough thumbnails for meaningful visual browsing;
- optional denser production-browser mode for high-volume work;
- search, filters, type/source/profile controls remain easy to reach;
- collections/sources may appear in a left rail when useful;
- metadata is secondary until selection/detail;
- asset detail opens without turning the default Library into a database table.

### 4.3 Review

Approved direction: **A + B from the first Review board**  
Reference: `references/selected/review-selected-A-B.jpg`

Purpose: deliberate human verification and decision before downstream scheduling/publishing.

Required composition:
- persistent queue/list of candidates;
- one selected candidate receives the dominant preview area;
- details/context adjacent to preview;
- clear Reject / Request changes / Approve actions;
- next item can be selected immediately from queue;
- edit is available as a secondary action/contextual editor.

Explicitly prohibited:
- Tinder/swipe interaction;
- full-screen gesture-driven approve/reject;
- feed-style rapid approval as the default;
- bulk approval as the primary interaction;
- mixing generation controls into Review.

Review remains the normal human approval boundary.

### 4.4 Calendar / Planner

Approved direction: **B + D**  
Reference: `references/selected/calendar-selected-B-D.jpg`

Purpose: visual editorial planning and scheduling.

Required composition:
- visual content calendar with media previews;
- status/platform/profile legible at a glance;
- unscheduled backlog available in the same planning context;
- drag/drop from backlog to date/time where safe and appropriate;
- month/week/day modes may exist if supported by the current model;
- opening an item uses contextual detail rather than a technical screen.

### 4.5 Brand

Approved direction: **B only**  
Reference: `references/selected/brand-selected-B.jpg`

Purpose: define the identity and operating guidance of a brand/profile.

Required content:
- tone of voice;
- visual identity;
- content pillars;
- target audience;
- reference assets;
- editable brand guidance.

Explicitly prohibited:
- KPI cards;
- publishing counts;
- engagement/performance statistics;
- recent-activity analytics;
- turning Brand into an operational dashboard.

Brand describes **who the brand is and how content should feel**, not how it performed.

### 4.6 Settings

Approved direction: **A + D**  
Reference: `references/selected/settings-selected-A-D.jpg`

Purpose: predictable configuration without exposing technical complexity to normal operators.

Required composition:
- simple category navigation on the left;
- clean forms/content on the right;
- clear Basic vs Advanced/Developer separation;
- common settings remain readable and calm;
- diagnostics, providers, raw model details and developer controls are moved into Advanced/Developer.

### 4.7 Integrations

Approved direction: **A hub -> C detail**  
Reference: `references/selected/integrations-selected-A-C.jpg`

Hub:
- clear connection overview;
- status per integration;
- grouped or filterable categories;
- one obvious Add/Connect action;
- no raw credentials in normal UI.

Integration detail:
- connection status/account;
- permissions/capabilities;
- safe enable/disable controls;
- platform-specific configuration;
- advanced/debug information only under Advanced.

Commercial SaaS rule remains binding: normal customers should not need to create provider developer apps or paste provider secrets for ordinary OAuth flows.

### 4.8 Analytics

Approved direction: **A + B**  
Reference: `references/selected/analytics-selected-A-B.jpg`

Purpose: answer both “what happened?” and “which content drove it?”.

Required composition:
- high-level performance overview and trend;
- compact KPI summary;
- best-performing content visible;
- content-performance table/ranking or drilldown;
- platform breakdown/filtering;
- enough context to move from aggregate result to specific content.

Do not make analytics a wall of unrelated vanity metrics.

### 4.9 Content Run

Approved direction: **B + D**  
Reference: `references/selected/content-run-selected-B-D.jpg`

Purpose: represent **execution/orchestration**, not publishing/editing.

Content Run may expose:
- input/brief;
- pipeline stages and current stage;
- progress;
- model/workflow/provider where relevant;
- frozen parameters;
- outputs/results/variants/artifacts;
- duration/cost if available and trustworthy;
- failures/gaps/retries;
- provenance;
- advanced tabs for parameters/logs/files/diagnostics.

Strict boundary:

```text
Content Run = execution + outputs + diagnostics
Review      = human content decision
Calendar    = scheduling/planning
Publishing  = downstream external action
```

Explicitly prohibited in Content Run:
- post caption editor as a publishing surface;
- platform scheduling controls;
- final publish controls;
- merging run diagnostics and publication configuration into one screen.

A run can produce copy/scripts/media as outputs, but editing/publishing those outputs belongs to their appropriate downstream product surface.

## 5. Developer / Advanced mode

Developer detail must be centralized and intentional.

Normal operator view should not show by default:
- internal job IDs;
- raw enums;
- provider payloads;
- retry internals;
- stack traces;
- raw API responses;
- low-level model/runtime diagnostics.

Advanced/Developer may expose these where useful for support and debugging.

## 6. CSS and component migration strategy

The old cascade is a system to retire, not to keep polishing.

Rules:
1. Do not create another global override layer loaded after all legacy CSS.
2. No “operator-ui-v2.css fixes legacy” strategy.
3. Build one semantic token layer, one base layer and reusable primitives/layout components.
4. New screens own their styles cleanly; legacy styles should not leak into them.
5. Migrate complete surfaces one at a time.
6. Delete legacy styles when their final consumer is migrated.
7. Do not mass-delete all old CSS before replacement screens exist.
8. Do not introduce a new frontend framework merely because the UI is being rewritten.
9. Avoid broad search/replace across CSS/JS.
10. New `!important` should be treated as an exception requiring a written reason; target is zero new override-based architecture.

## 7. Responsive contract

Every completed screen must be verified at:
- desktop: >= 1440 px;
- mobile: around 390 px.

Mobile requirements:
- no duplicated desktop/mobile navigation simultaneously;
- primary task remains immediately accessible;
- dense side panels collapse into drawers/sheets/context views;
- previews remain usable;
- actions remain reachable without horizontal overflow;
- do not preserve desktop multi-column layouts by shrinking text.

## 8. State contract

Any view with asynchronous data must support relevant states explicitly:
- loading;
- working/running;
- empty;
- ready;
- partial/failure;
- blocked;
- retry/recovering where applicable.

Blank content areas that look like a crash are not acceptable.

## 9. Scope and architecture constraints

The rewrite changes presentation and interaction structure. It does not authorize:
- a second orchestration engine;
- parallel state models;
- bypassing Review;
- provider write-policy changes;
- unrelated backend refactors;
- architecture changes merely to make the new UI easier to code.

Extend existing canonical services/models wherever possible.

## 10. Definition of UI completion

A screen is complete only when:
- requested behavior is implemented;
- reference hierarchy is recognizable in the real rendered product;
- desktop and mobile were visually inspected;
- browser console has no startup/runtime errors relevant to the screen;
- relevant tests pass;
- stale tests are updated when they assert intentionally removed legacy UI;
- no obsolete UI was restored only to satisfy old smoke assumptions;
- screenshots are captured and compared against the approved reference direction;
- no known blocker is hidden.
