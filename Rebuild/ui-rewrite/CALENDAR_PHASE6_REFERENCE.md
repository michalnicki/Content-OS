# Calendar / Planner — approved B + D implementation reference

Status: APPROVED / binding for Phase 6
Updated: 2026-11-11

Approved direction: **B + D**

## Product role

Calendar / Planner is the editorial planning workspace. It must let the operator understand what is planned, what is unscheduled and what requires intervention without turning into a publishing-admin table.

## Existing canonical behavior to preserve

Current implementation already provides:
- 7-day, 14-day and month views;
- real calendar items from canonical Calendar/Post/EditorialSlot state;
- thumbnail previews where assets exist;
- status-aware items;
- drag eligibility only for safe existing states;
- opening contextual item detail;
- Post/history management;
- Meta history sync/read-only performance context.

Do not replace this with a second calendar model or browser-only planner state.

## Approved composition

### B contribution: visual editorial calendar

Primary surface:
- visual dates/time;
- media thumbnails;
- profile/platform/status legible at a glance;
- selected item opens contextual detail;
- current day and scheduling problems visually clear.

Calendar content should be understandable visually before reading raw status text.

### D contribution: planning backlog

The same planning context must expose **unscheduled/backlog work**.

Required:
- unscheduled approved/ready items visible beside or below the calendar;
- clear distinction between scheduled calendar and backlog;
- safe drag/drop from backlog to date/time only if existing backend semantics support it;
- if canonical scheduling rules require a dialog/confirmation, use that instead of inventing client authority.

Do not fabricate backlog from unrelated drafts merely to fill the pane.

## Desktop

At >=1440:
- calendar is the dominant surface;
- backlog is a persistent secondary rail/panel when useful;
- detail appears contextually without replacing the whole planner;
- avoid more than two primary planning regions.

## Mobile

At ~390:
- single vertical planning flow;
- switch between calendar and backlog without squeezing desktop columns;
- week/day-oriented presentation may take priority over full month density;
- thumbnails and actions remain usable;
- no horizontal page overflow.

## Status hierarchy

Normal operator UI should use human labels for:
- planning;
- production;
- Review;
- approved/scheduled;
- published;
- problem/blocked.

Raw enums stay Advanced/Developer.

## Publishing boundary

Calendar may plan/schedule using existing canonical scheduling authority. It must not bypass:
- Human Review;
- publishing policy;
- provider reconciliation;
- destination permissions.

## CSS ownership

Current Calendar presentation is spread through legacy Product UI/global styles.

Phase 6 should:
- create clean Calendar-owned presentation;
- retire Calendar-specific legacy selectors after migration;
- leave shared styles used by other un-migrated screens intact;
- add no new global override layer and no architectural `!important`.

## Acceptance

- visual calendar clearly dominates;
- backlog is present and useful;
- real thumbnails/status/profile/platform context visible;
- existing 7/14/month behavior remains unless intentionally superseded by a better responsive control;
- drag/drop respects current scheduling safety;
- Post/history functionality remains reachable but does not dominate Planner;
- desktop/mobile rendered and inspected.
