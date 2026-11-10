# Slice D — Review Feed + Post-Approval Scheduling v1

Built from dev d4094f6bb9cd3c69ea89f852fe32faa000376808 after Slice C.
Rolling Autonomy as a whole remains incomplete.

## Decision queue

The primary Review surface shows one media-first card, its profile, session/Content Run
provenance, theme, format, proposed date, copy, rationale and available QA score.
Existing carousel controls and native video playback stay in place. Copy is editable
inline without requiring a model; existing Copy Chat remains callable separately.
Approve/reject advance the queue; buttons are guarded while a decision is in flight.

GET /api/review/{profile_id}/feed derives a deterministic queue from existing
EditorialSlot/ReviewOption relationships plus unlinked manual Posts (all platforms).
It returns items, remaining count, publishing policy and latest slot approval result.
Created time plus stable source ID orders the feed across refresh/restart. The existing
GET /api/review/{profile_id} grouped API remains compatible. No second Review model
or persisted provenance store was introduced. Alternatives remain variants of the same
slot; rejecting one option leaves its undecided alternatives available.

## Approval and internal scheduling

The existing option approve/reject/edit endpoints remain in use. The feed's manual
Post approval uses POST /api/review/posts/{post_id}/approve. Ownership stays workspace /
profile scoped; decision mutations require an existing editing or reviewer role.

For a slot, one SQLite transaction claims its undecided state, reads the latest copy,
materializes one Post and its PostAssets, marks the chosen option APPROVED and siblings
REJECTED, links EditorialSlot.post_id, and persists approval feedback and internal date.
That existing post link plus the selected option status is the canonical idempotency
relationship. There is no fuzzy caption/date matching and no pre-Review Post creation
for Content Runs. Manually created Posts already exist and are approved in place.

The internal timing recommendation lives in the existing scheduler. Valid future planned
timing is retained. Missing/expired timing chooses a free 18:10 audience-local slot over
the next 21 days, respecting approved occupancy and daily_post_cap. Existing planning
already carries strategy/theme/timing rationale; no new performance model is introduced.
An occupied explicit proposed time or exhausted capacity is surfaced rather than moved
silently. Other content is never rewritten.

For slot conflicts, the decision remains durably APPROVED, the new Post has no publish_at,
and EditorialSlot.scheduling_error explains the blocker. The proposed slot date remains
context. The receipt is returned by approval/replay and exposed as the latest decision
in the feed. Resolve its date through existing Post/Calendar controls. A conflicting
manual Post approval rolls back and leaves that manual item undecided with an error.

Migration 10 adds only EditorialSlot.scheduling_error, with an empty default. Existing
local SQLite data and existing links are preserved. No scheduler or queue was added.

## Provider safety and compatibility

Approval commits internal materialization before any downstream provider handoff.
Publishing-disabled profiles never enter provider writes. Non-Facebook Posts enter
internal SCHEDULED state; the existing due scheduler still checks publishing policy.
For Facebook, PostDistribution records the internal plan. When publishing is explicitly
enabled, the previously established Core Daily Workflow native scheduling handoff may
run after approval. This preserves that tested contract rather than adding unattended
publishing or coupling autonomy to permission.

Provider errors remain visible in the receipt/slot and existing distribution error.
Approval replay never repeats provider handoff, including UNKNOWN/ambiguous outcomes;
existing reconciliation / explicit publication controls remain authoritative. A crash
before handoff can leave a locally approved Facebook plan for explicit downstream action;
startup never guesses whether a provider write happened and blindly resubmits it.

Reject creates no Post and never calls a provider. Duplicate rejects do not append
another decision. Edit preserves option identity and duplicate unchanged copy does not
append more feedback. Approved/rejected options cannot be edited/reapproved into another
Post. Approving a rejected sibling cannot return another option's Post as its own.

## Restart and verification

Interruption before transaction commit rolls back the decision and Post creation.
After commit, Post, chosen option, date and canonical slot link already exist together;
replay returns that same work. An after-commit crash cannot create a duplicate Post.
Concurrent approvals are protected by the slot compare-and-set and SQLite transaction.

Regression tests cover deterministic feed, editing/latest copy, approve/reject replay,
sibling protection, conflicts, expired timing/gaps, disabled publishing, concurrent
approval, restart before/after commit, manual Posts and additive migration preservation.
The actual Slice C operator API test continues from 20 ready candidates through edit,
approval/rejection and internal scheduling, with Meta transport blocked. Existing Meta
native lifecycle/reconciliation tests remain required.

Browser smoke exercises the primary feed on 1440px desktop and 390px mobile: inline
edit, carousel browsing, approval, rejection, refresh and decision receipt, using the
real local API with external publishing disabled. Screenshots accompany existing nav /
theme / console checks. A scoped mobile grid correction keeps media and carousel
controls visible rather than collapsing the visual column.

Real provider scheduling/publishing E2E is not implied by mocked provider tests. Existing
provider acceptance, credentials, policy/compliance controls and workstation LM Studio /
Comfy/GPU acceptance remain applicable.

**Slice D automated acceptance complete; real provider scheduling/publishing acceptance remains governed by existing downstream provider acceptance.**
