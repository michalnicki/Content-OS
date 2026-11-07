# Campaign Core v1

Updated: 2026-11-07
Status: FUTURE MILESTONE AFTER Rolling Autonomy v1. Do not activate until Rolling Autonomy v1 is accepted.

## Why this milestone exists

Rolling Autonomy v1 makes one profile capable of maintaining a healthy future content pipeline automatically.

Campaign Core v1 is the next layer: it turns a business brief into a bounded campaign context that the autonomous production pipeline can execute.

The target user experience is:

business brief
-> research
-> campaign strategy
-> funnel / audience / positioning
-> content concepts
-> production requirements
-> Rolling Autonomy execution
-> Review
-> distribution
-> performance / learning

The campaign is the business parent. Posts, slots, review options, creatives, videos and ads are outputs of the campaign.

## Existing foundations to reuse

Already present:
- Campaign model;
- campaign_id on Post;
- campaign_id on ContentSession;
- campaign_id on EditorialSlot;
- campaign links in Ads domain;
- ResearchSignal;
- Strategy Engine;
- ContentSession / PipelineJob;
- ReviewFeedback;
- PostDistribution / PublicationOperation;
- Analytics / performance snapshots;
- BrandKit / Profile / policy context.

Do not introduce a parallel campaign pipeline. Extend the existing orchestration.

## Campaign types: organic and paid

Campaign is a strategic container, not a synonym for advertising spend.

Campaign Core must support at least:

### Organic campaign
- no ad budget is required;
- still has a business objective, audience, funnel logic, offer/message, content sequence and KPIs;
- posts can intentionally move the audience through awareness -> consideration -> trust -> conversion;
- sales-oriented content is allowed without becoming an Ads campaign;
- organic campaign content may later become a source for paid testing.

### Paid campaign
- uses the same campaign strategy/context but adds paid distribution;
- may define budget, paid objectives, Ads policy, creative tests and paid KPIs;
- Ads are an optional distribution layer on top of campaign strategy, not the definition of the campaign itself.

A campaign may evolve from organic to paid without losing its original lineage, content concepts, evidence or performance history. Promotion/boosting should attach paid distribution/experiments to the existing campaign rather than force a duplicate campaign.

## 1. Campaign brief as durable source of truth

Campaign must own at least:
- workspace/profile;
- name;
- business objective;
- offer/product/service;
- target audience hypotheses;
- market / region / language;
- start/end window;
- target platforms;
- KPI targets;
- constraints;
- campaign status;
- campaign distribution mode: organic / paid / hybrid;
- paid budget/policy only when applicable;
- original operator brief;
- approved strategy snapshot;
- approved funnel definition;
- approved content directions;
- campaign learnings.

The original brief must remain immutable/auditable after later edits. Store revisions instead of silently overwriting the source request.

## 2. One-brief campaign proposal

The operator should be able to enter a short brief such as:

"Leasing campaign for small-business owners in Poland."

Content OS should prepare a proposal containing:
- audience hypotheses;
- pains / objections / motivations;
- researched market context;
- positioning;
- 2-4 campaign angles;
- funnel stage(s);
- primary message;
- hooks;
- CTA directions;
- recommended content formats;
- recommended production requirements;
- testable hypotheses;
- recommended KPIs.

The system must distinguish:
- verified evidence;
- owned-performance evidence;
- inferred hypothesis;
- operator-provided fact.

Never present hypotheses as researched facts.

## 3. Campaign Research context

Campaign research reuses ResearchSignal and Trend Engine.

Required:
- campaign-specific topic expansion from the brief;
- retain provenance, timestamps, source URLs and confidence;
- separate evergreen audience/market evidence from fast-moving trends;
- Strategy consumes assessed evidence rather than raw signal sums;
- no fake or synthetic trend rows;
- operator can inspect why a strategic recommendation exists.

No requirement to add many new providers in v1.

## 4. Campaign Strategy snapshot

Persist a campaign-level strategy snapshot separate from the rolling profile strategy.

It should contain:
- campaign objective;
- audience;
- offer;
- positioning;
- campaign angles;
- funnel;
- content pillars;
- hooks / message families;
- CTA families;
- format priorities;
- distribution assumptions;
- hypotheses / experiments;
- KPI definitions;
- evidence references;
- confidence.

A campaign strategy may use profile-level performance/trend intelligence but must not overwrite the global profile strategy.

## 5. Human Review for campaign direction

Before expensive production, the operator should review campaign direction.

Use the existing Review interaction model rather than inventing a separate approval system.

The operator should be able to:
- approve campaign direction;
- reject;
- edit;
- choose between campaign angles;
- request more like this;
- approve/reject individual concepts.

No automatic campaign approval in v1.

## 6. Campaign content plan

After strategy approval, create campaign-owned ContentSessions / EditorialSlots.

Required:
- every campaign slot has campaign_id;
- preserve campaign objective / funnel stage / angle / hook lineage;
- slots coexist with ordinary rolling editorial content;
- campaign scheduling respects already occupied calendar space;
- Rolling Autonomy fills general profile gaps but must not overwrite campaign commitments;
- campaign content can have higher priority where explicitly configured;
- no duplicate slot generation after retry/restart.

The rolling-autonomy engine remains the execution engine for media / quality / copy / review.

## 7. Campaign content object hierarchy

Move gradually toward the North Star hierarchy without a destructive rewrite.

Target conceptual hierarchy:

Workspace
-> Campaign
-> ContentItem
-> PublicationVariant
-> Destination

v1 may implement this incrementally.

Minimum v1 requirement:
- introduce a durable campaign content concept/entity rather than using Post as the only business object;
- one concept can later yield multiple platform variants;
- production artifacts remain linked to the concept;
- destination-specific copy/timing can diverge without duplicating the campaign concept itself.

Do not migrate every legacy Post immediately if that creates unnecessary risk.

## 8. Production handoff

Campaign Core does not build a second media pipeline.

Approved concepts hand off to:
- Creative Planner;
- Library/Media Intelligence;
- fixed Comfy generation where allowed;
- Quality;
- Copy;
- Review.

The same downstream production contracts from Rolling Autonomy are reused.

Campaign context must travel with the job:
- campaign objective;
- funnel stage;
- campaign angle;
- hook/message family;
- CTA family;
- audience;
- evidence refs.

## 9. Cross-channel publication variants

Campaign v1 should support the idea that one campaign concept may become multiple channel-specific outputs.

Minimum:
- Facebook/Instagram organic variants where connected;
- per-destination copy;
- per-destination format;
- per-destination schedule;
- shared master concept/media where appropriate;
- independent provider distribution state.

Do not add new providers solely to increase feature count.

## 10. Campaign calendar integration

Calendar must visually distinguish:
- rolling editorial content;
- campaign content;
- manual content.

Campaign Calendar requirements:
- campaign filter;
- campaign name/angle visible in item detail;
- campaign slot can be rescheduled without losing campaign lineage;
- campaign status and provider state remain separate;
- no campaign-specific scheduler outside the existing distribution lifecycle.

## 11. Campaign performance and learning

Campaign analytics should answer:
- which angle performed best;
- which hook/message family performed best;
- which format performed best;
- which funnel stage/content role performed best;
- what changed over the campaign;
- whether KPIs were met;
- which conclusions have enough evidence vs remain hypotheses.

Use:
- PerformanceSnapshot;
- ReviewFeedback;
- BusinessEvent where available;
- Ads performance when/if connected later.

Do not collapse all campaign learning into one vanity score.

## 12. Campaign lifecycle

Suggested states:
- DRAFT
- RESEARCHING
- STRATEGY_REVIEW
- APPROVED
- PRODUCING
- RUNNING
- PAUSED
- COMPLETED
- ARCHIVED
- ERROR

Transitions must be auditable and restart-safe.

## 13. Definition of Done

Campaign Core v1 is complete only when:

1. Create a campaign from one short brief.
2. Campaign stores profile/workspace/objective/audience/market/offer context.
3. Campaign Research produces evidence with provenance.
4. Campaign Strategy produces a persisted proposal with hypotheses vs facts distinguished.
5. Operator reviews/edits/approves the campaign direction.
6. Approval creates campaign-owned content concepts/slots without duplicates.
7. Rolling Autonomy executes production for those slots without a separate campaign worker stack.
8. Actual media + copy reach Review with campaign rationale.
9. Approving a campaign item creates/schedules exactly one provider object through the normal distribution lifecycle.
10. Calendar can filter and identify campaign content.
11. Restart during Research/Strategy/Production does not duplicate campaign work.
12. Campaign performance can be reported by angle/hook/format/content role.
13. Completing/pausing a campaign stops future campaign replenishment without breaking ordinary rolling autonomy.
14. Campaign content and ordinary profile rolling content coexist without overwriting one another.

## Explicitly outside this milestone

OUTSIDE THIS MILESTONE unless separately approved:
- full Video Studio/NLE;
- Commercial Creative Studio full editor;
- autonomous Ads spend control;
- landing-page builder;
- arbitrary multi-agent orchestration;
- dynamic Comfy workflow routing;
- auto-approval without Review;
- model fine-tuning;
- full migration of every legacy object to the final hierarchy.

## Recommended implementation slices

1. Campaign brief + strategy contract
   - campaign revisions;
   - campaign research context;
   - strategy snapshot;
   - Review approval of direction.

2. Campaign content hierarchy + Rolling Autonomy handoff
   - ContentItem/concept layer;
   - campaign-owned slots/sessions;
   - calendar coexistence;
   - restart/idempotency.

3. Campaign performance + learning
   - campaign filters;
   - angle/hook/format attribution;
   - KPI progress;
   - campaign learnings / next iteration.

Milestone is the planning unit. Keep PR count small and cohesive.
