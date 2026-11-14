# Milestone Governance

Updated: 2026-11-09
Status: BINDING PROJECT GOVERNANCE

## Core rule

The active milestone is the highest-priority implementation constraint in Content OS.

A later milestone may be discussed, researched, designed or documented, but it must not be implemented merely because it is technically feasible or because a user casually says "start it".

## Mandatory two-step confirmation

If a requested implementation is outside the active milestone:

1. Stop before repository writes.
2. Mark the request **OUTSIDE CURRENT MILESTONE**.
3. State the active milestone.
4. State the approved sequence and where the requested work belongs.
5. Explain the concrete rework risk: unstable contracts, duplicate architecture, invalidated models/migrations, wasted engineering time or token spend.
6. Ask whether the user intentionally wants to change/override the milestone.
7. Wait for a separate explicit confirmation.

Only then may implementation start.

The initial request to "start", "implement", "build", "make a branch", "do groundwork", etc. does not count as the second confirmation.

## Prohibited before confirmation

For future-milestone work:
- no branch creation;
- no code changes;
- no schema/model/migration changes;
- no implementation tests;
- no implementation PR;
- no merges;
- no "safe groundwork", "foundation", "scaffolding" or "low-dependency prep" loophole.

## Allowed before confirmation

- roadmap discussion;
- milestone definition;
- dependency analysis;
- risk analysis;
- future architecture notes;
- non-executable documentation marked FUTURE/PROPOSED.

## Default under uncertainty

If it is unclear whether a task belongs to the active milestone, treat it as out of scope and ask before implementing.

## Current agreed sequence

As of 2026-11-09:

1. Core Daily Workflow v1 — ACCEPTANCE CLOSED; maintenance-only unless a regression blocks the active milestone
2. Rolling Autonomy / Content Orchestration — ACTIVE
3. Campaign Core v1 — FUTURE AFTER Rolling Autonomy

The active milestone source of truth is `docs/CURRENT_MILESTONE.md`.

Video Studio, large batch-generation factories, Ads expansion and other major modules remain later/future unless the user explicitly changes the milestone through the two-step gate.

## Why this exists

Content OS has many attractive modules. Starting them early can look like progress while actually creating rework. This rule protects the project from spending engineering time and model tokens on interfaces that the preceding milestone has not yet stabilized.

Milestones are dependencies, not labels.
