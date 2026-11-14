# Core Daily Workflow v1

Updated: 2026-11-06
Status: binding near-term milestone for Content OS. Issue: #75.

## Why this milestone exists

On 2026-11-06 Content OS successfully published its first real Facebook Page post. This proves the end-to-end provider path is viable. The next goal is not expansion into more showcase modules. The next goal is to turn the proven path into a daily workflow that is predictable, reversible, externally visible and understandable by a normal operator.

Until this milestone passes live E2E on the culinary Facebook profile, new Campaign/Ads/Video/Creative surface expansion is secondary.

## Binding milestone-governance rule

This milestone is the current planning authority.

- Work that directly advances the acceptance criteria in this document has priority.
- Ideas outside this milestone must be explicitly marked **OUTSIDE CURRENT MILESTONE**.
- Do not convert an out-of-scope idea into a new milestone, implementation plan or immediate engineering task unless the user explicitly changes or approves the milestone.
- Technical feasibility is not sufficient reason to expand scope.
- While fundamental Core Daily Workflow issues remain unresolved, reliability, lifecycle correctness, provider truth, Review/Calendar usability and live E2E take precedence over new modules.
- Valuable out-of-scope ideas may be noted for later, but the recommended next action must remain inside this milestone.
- Do not be overly agreeable about feature expansion. Challenge scope expansion when it competes with unfinished milestone fundamentals.

Examples:
- "Generate 100 food images from trends" is potentially valuable, but while Core Daily Workflow v1 is unfinished it is **OUTSIDE CURRENT MILESTONE** and should wait.
- A missing delete/reschedule/reconcile action in the current Facebook workflow is inside the milestone and should take precedence.

The milestone may change only after explicit user approval.

### Scope-change confirmation gate

A request to implement work outside this milestone is not, by itself, permission to switch milestones.

If implementation is requested for Rolling Autonomy, Campaign Core, Video Studio, Ads expansion, batch generation or any other later module while this milestone remains active, the assistant/agent must stop before making repository changes and explicitly ask whether the user intends to override/change the active milestone.

The warning must include:
- that the work is **OUTSIDE CURRENT MILESTONE**;
- that Core Daily Workflow v1 is still active;
- where the requested work sits in the agreed sequence;
- the risk of burning time/tokens on contracts likely to change after unfinished milestone work.

Without a second explicit confirmation of milestone change, do not:
- create a feature branch for that work;
- modify code/schema/models/migrations;
- create an implementation PR;
- perform "groundwork" or "foundation" implementation;
- merge future-milestone work.

Planning/documentation of future milestones is allowed, but implementation is blocked.

## Product principle

A normal operator should be able to complete:

create or AI-create -> Review -> schedule or publish -> edit/reschedule/cancel/publish-now -> verify on native provider -> analyze

without opening technical System diagnostics.

Content OS should act as the marketing intelligence/control plane. Native providers remain the source of truth for provider-owned objects after handoff.

## 1. Calendar and Meta Planner

### Editorial truth vs provider truth

Content OS Calendar can contain local editorial objects before they are approved. A draft/editorial slot does not need to exist in Meta.

Once an approved Facebook post receives a publishing time, the normal path is remote-first:
- create a real scheduled object in Meta;
- persist the exact remote object ID and provider connection;
- read it back/reconcile it before showing "Zaplanowany na Facebooku";
- expose the same schedule to people who use only Meta Business Suite.

There should not be a normal-user step named "schedule also on Facebook". If the destination is Facebook and native scheduling is supported, scheduling means scheduling on Facebook.

### Bidirectional reconciliation

Content OS -> Meta:
- schedule;
- reschedule;
- publish now;
- cancel/unschedule.

Meta -> Content OS:
- fetch scheduled provider objects;
- detect changed time;
- detect deletion/publish;
- update local mirror;
- surface mismatch as reconciliation/error state, not as silent success.

A post scheduled for five minutes from now must be visible to a collaborator in Meta Business Suite even if they never open Content OS.

## 2. Publication/distribution state model

Current Post.SCHEDULED is overloaded and must not remain the durable model for:
- local editorial planning;
- retry timing;
- confirmed Meta scheduling.

Target separation:

Content/review state:
- DRAFT
- IN_REVIEW
- APPROVED
- REJECTED
- ARCHIVED

Destination/distribution state:
- UNSCHEDULED
- LOCAL_PLANNED
- REMOTE_SCHEDULED
- PUBLISHING
- PUBLISHED
- FAILED
- UNKNOWN
- CANCELLED

"Remove from plan" must not mean REJECTED.

Introduce a durable destination/distribution record per post + provider connection. It should own:
- profile/post;
- provider/platform;
- provider connection/resource;
- remote object ID;
- intended and provider-confirmed schedule;
- distribution state;
- permalink when available;
- last reconciliation timestamp/error.

Publication operations should be append-only history, not a single mutable row constrained to one attempt per post/platform. Expected operation types:
- SCHEDULE
- PUBLISH_NOW
- RESCHEDULE
- CANCEL
- RECONCILE
- PUBLISH

Every operation should preserve timestamps, request fingerprint, provider result, remote ID and ambiguity/error state.

Do not encode provider state inside Post.external_id prefixes or mixed JSON/string meanings.

## 3. Image generation UX: mandatory Prompt Agent

Normal users do not author ComfyUI prompts.

Normal input is a visual brief / intent, for example:
"Carbonara on a wooden table, appetizing but natural, warm restaurant evening light, no text."

Required path:
user brief
-> selected Profile + BrandKit + campaign/post context
-> local LM Prompt Agent
-> validated structured generation spec
-> approved fixed workflow/preset
-> ComfyUI

Reuse and extend app/services/prompt_agent.py. Manual quick generation and autonomous generation must use the same prompt contract.

No raw-prompt fallback if the LM is unavailable. Fail clearly and ask the operator to start/configure the local planning model.

Everyday UI exposes:
- visual brief;
- format;
- optionally a simple model/style choice if product-approved.

Technical controls (positive/negative prompt, seed, sampler, scheduler, steps, CFG, raw dimensions) belong in read-only diagnostics or advanced/admin tooling.

Persist debug metadata:
- user_brief;
- final_positive_prompt;
- final_negative_prompt;
- prompt model + version;
- workflow/preset;
- seed;
- allowed generation settings;
- context/additional instruction sources.

The existing stateless guarantee remains mandatory: no previous prompt/job/chat/asset instructions may leak into a new generation unless explicitly selected.

## 4. Review must be one product surface

Manual Post records and autonomous ReviewOption records may have different backend provenance, but the operator should not see two independent Review products.

Any object that needs a human decision appears in one Review experience with:
- preview;
- copy;
- destination;
- intended time;
- source/provenance;
- rationale when AI-generated;
- Approve;
- Edit;
- Reject;
- More like this / regenerate when relevant.

Approval must not silently create a local-only SCHEDULED state when the intended destination requires confirmed native scheduling.

## 5. Calendar UX minimum

Calendar is a central operator surface, not a read-only visualization.

Every scheduled/approved item must support the applicable subset of:
- view/preview;
- edit copy;
- replace media;
- set date/time;
- drag to date + normal time picker/popover;
- publish now;
- cancel/unschedule;
- delete/archive content where allowed;
- duplicate;
- open provider/native object when URL exists;
- see provider-sync state and last sync/error.

Avoid browser prompt() as final UX.

Clicking an empty calendar slot should be able to open creation with date/time prefilled. Later this can also offer "Propose" to let Research/Strategy generate a draft.

## 6. Operator shell

Primary daily surfaces:
- Review
- Calendar
- Library
- Analytics
- System

Ads may become primary when genuinely connected/useful. Command Center, Campaigns, Creative Studio and Video Studio should remain hidden/experimental until their core tasks are operational.

Research should mostly surface contextually as evidence/rationale in proposals and analytics rather than require the operator to discover a separate research module.

Startup should lazy-load view-specific heavy data so Review is not blocked by unrelated Research/Ads/Comfy subsystems.

## 7. Analytics direction

Do not optimize for decorative KPI cards.

The useful output is:
- what happened;
- what the system learned;
- confidence;
- what changed in the next strategy.

Facebook history should evolve to a canonical external-post model plus append-only performance snapshots over time. Do not overwrite previous measurement points if learning from trends is a goal.

Persistent provider sync cursors/checkpoints belong in the database, not browser sessionStorage.

## 8. Competitive product lessons

Common baseline established by Buffer, Sprout Social, Hootsuite, Later and Metricool:
- calendar is an active workspace;
- reschedule/edit/delete/publish-now are basic operations, not premium edge cases;
- review/approval belongs in the publishing lifecycle, not a separate disconnected product;
- AI assistance should create normal editable content objects;
- collaborators need predictable provider-visible schedules.

Content OS should meet this baseline, then differentiate through:
Research -> Strategy -> Asset selection/generation -> QA -> Review -> Distribution -> Performance -> Learning.

Do not try to win by recreating every checkbox in Meta Business Suite.

## 9. Development process

Milestone is the planning unit. PR is only a Git transport mechanism.

Prefer a small number of cohesive milestone PRs with multiple commits:
1. Distribution state + Meta reconciliation.
2. Generative UX + mandatory Prompt Agent.
3. Unified Review/Calendar UX where separation is necessary.

Do not create one PR per UI papercut.

Before coding a core user task, run a task-completeness audit:
- create;
- view;
- edit;
- delete/archive/cancel;
- duplicate where relevant;
- change state;
- recover/reconcile;
- permissions;
- empty/loading/error states;
- persistence after reload;
- provider sync if external.

## 10. Definition of Done

CI green is not production-ready for provider integrations.

A user-facing feature is complete only when relevant cases pass:
1. happy path;
2. edit;
3. cancel/delete;
4. empty state;
5. loading state;
6. failure state;
7. retry/reconcile;
8. permissions;
9. persistence/reload;
10. external provider verification.

Provider workflow stages:
implemented -> CI passed -> local UI checked -> real provider E2E passed -> production-ready.

## 11. Live acceptance scenario

Use the culinary Facebook test profile.

1. Create text post -> approve -> publish now -> exactly one real Page post.
2. Create image post from natural-language visual brief -> LM Prompt Agent -> Comfy -> Library -> Review.
3. Schedule text post -> visible in Content OS and Meta Planner.
4. Schedule image post -> visible in both.
5. Change time in Content OS -> same remote Meta object has new time.
6. Change time in Meta -> Content OS background reconciliation reflects it without a manual sync button.
7. Publish scheduled post now -> same remote object, no duplicate.
8. Remove scheduled post -> remote/local agree and content is not mislabeled REJECTED.
9. Ambiguous provider result -> UNKNOWN/reconciliation; never blind retry.
10. Switch profile -> destination account cannot silently change.
11. Reload/restart -> state remains correct.
12. A scheduled post created directly in Meta is discovered into Content OS exactly once and keeps the same remote identity.
13. Ambiguous provider create without a returned ID recovers only from unique provider evidence; otherwise remains UNKNOWN without retry.
14. Analytics/history can attach published provider object and later measurements.

Passing this scenario is the next product milestone.

## Implementation slice and verification record

The first cohesive implementation introduces a Facebook distribution ledger while retaining `Post.status` as a compatibility projection, mandatory manual Prompt Agent, and shared Review/Calendar actions. Its exact scope, conservative deletion/ambiguity behavior, migration decisions, remaining work and live acceptance checklist are recorded in [CORE_DAILY_WORKFLOW_V1_AUDIT.md](CORE_DAILY_WORKFLOW_V1_AUDIT.md). This does not mark the full milestone or real-provider acceptance complete.
