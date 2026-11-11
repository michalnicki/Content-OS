# Review — approved A + B implementation reference

Status: APPROVED / binding for UI Rewrite Wave 2
Updated: 2026-11-11

This document translates the approved **Review A + B from the FIRST Review concept set** into an implementation-grade contract.

It supersedes the older swipe/Tinder interaction wording while preserving the same Human Review authority and backend decision model.

Read with:
- `docs/REVIEW_FEED_SCHEDULING_V1.md`
- `docs/ui/UI_REWRITE_SPEC_V2.md`
- `docs/ui/UI_REWRITE_AGENT_CONTRACT.md`

## Product role

Review is the deliberate human decision boundary.

It answers:
- What is waiting for my decision?
- Which item am I inspecting now?
- Is the media/copy/context good enough?
- Do I approve, reject, request changes or edit?
- What remains in the queue?

## Approved composition

### A contribution: Focus Review

The selected item dominates the workspace.

Required:
- large media-first preview;
- readable copy/text;
- profile/provenance/context;
- proposed date where relevant;
- rationale/QA information where useful;
- explicit decision actions.

The screen should support careful inspection, not rapid swiping.

### B contribution: persistent Review Queue

A persistent queue/list remains visible or immediately reachable.

Each queue item should show enough to choose the next candidate:
- thumbnail/preview when available;
- profile;
- type/status;
- short identifying text;
- optional proposed date/format;
- selected state.

Selecting a queue item changes the dominant preview.

Do not require completing a decision before inspecting another item unless backend behavior specifically requires it.

## Desktop target

At >=1440:
- queue occupies a stable side region;
- selected preview occupies the dominant central region;
- detail/decision context may occupy a secondary side region or lower section;
- preview should remain visually dominant;
- decision actions remain obvious and stable.

Prefer 2–3 functional regions:
1. queue;
2. preview;
3. context/actions.

Do not create a feed of equal cards.

## Mobile target

At ~390:
- preview remains first-class;
- queue becomes a compact horizontal strip, drawer, sheet or clearly accessible list;
- actions remain reachable without requiring swipe gestures;
- copy/details stack below preview;
- no horizontal page overflow;
- carousel/media navigation remains usable.

## Decision actions

Preserve existing canonical mutations.

Required actions where supported:
- Approve;
- Reject;
- Request changes if current backend supports that exact authority/contract;
- Edit copy as a secondary action.

Do not invent a new decision state merely to match the mockup.

If the current backend has Approve/Reject/Edit but no canonical Request Changes endpoint/state, represent change-request workflow using the smallest existing canonical mechanism or record it as follow-up. Do not create a parallel Review model inside a UI rewrite.

## Explicitly prohibited

- Tinder/swipe as primary interaction;
- gesture-only approve/reject;
- full-screen one-card queue with no persistent queue access;
- rapid feed approval as the organizing metaphor;
- bulk approve as primary UX;
- generation controls;
- publishing controls;
- provider controls.

## Existing backend contract to preserve

From `docs/REVIEW_FEED_SCHEDULING_V1.md`:
- deterministic feed from EditorialSlot/ReviewOption relationships + manual Posts;
- existing approve/reject/edit endpoints remain canonical;
- no second Review model/provenance store;
- alternatives remain variants of the same slot;
- approval may materialize one Post and internal scheduling under existing authority;
- rejection creates no Post and no provider write;
- replay/idempotency/concurrency guarantees remain;
- external publishing remains policy controlled;
- inline copy edit remains allowed;
- carousel/video playback remain supported.

## Queue semantics

The persistent queue is a presentation change, not a new queue backend.

Use the current deterministic feed/order.

Do not add a second persisted queue table or browser-only authority.

## Decision safety

While a decision is in flight:
- guard actions;
- avoid duplicate mutations;
- preserve current idempotent behavior;
- do not optimistically fabricate approval results.

After a decision:
- update/remove/advance queue using canonical response/refresh;
- preserve receipt/error information where relevant.

## CSS ownership

Review should own its presentation through its dedicated stylesheet/component layer.

Retire obsolete swipe/Tinder-specific presentation rules when no longer consumed.

Do not preserve obsolete UI only for stale smoke tests.

## Acceptance

The final rendered screen must clearly look like:
- queue + focused inspector;
- media-first;
- deliberate human decision;
- no Tinder/swipe-first metaphor;
- same backend Review authority and safety as before.
