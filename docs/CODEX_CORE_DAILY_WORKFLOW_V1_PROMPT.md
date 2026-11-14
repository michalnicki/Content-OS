# Codex task: Core Daily Workflow v1

You are working in repository `michalnicki/Content-OS` on branch `dev`.

Before changing code, read:
- `AGENTS.md`
- `docs/PRODUCT_CONTRACT.md`
- `docs/MARKETING_OS_NORTH_STAR.md`
- `docs/CORE_DAILY_WORKFLOW_V1.md`
- GitHub issue #75

## Context

On 2026-11-06 Content OS successfully published its first real Facebook Page post. That proves the basic end-to-end publishing path works.

The next milestone is **not** more modules. The priority is to make the daily content workflow reliable and understandable:
create/AI-create -> Review -> schedule/publish -> reschedule/cancel/publish-now -> provider-visible state -> analytics.

Do not expand Campaign/Ads/Video/Creative surfaces in this task.

Two high-priority defects are confirmed:

1. A schedule created/moved in the Content OS calendar may remain local and not appear in Meta Business Suite Planner. For an APPROVED Facebook post with a publishing time, the normal path must become Meta-native scheduling and must be reconciled back from Meta.

2. The manual image generator currently lets the user's textarea text flow directly into `positive_prompt` and ComfyUI. This is product-wrong. Normal users must provide a visual brief; a local LM Prompt Agent must transform it into a validated structured generation spec before ComfyUI. No raw-prompt fallback for normal generation.

## Working method

Do an audit before implementation.

First inspect the current `dev` implementation, especially:
- `app/models.py`
- `app/services/publication_service.py`
- `app/services/publisher.py`
- `app/services/meta_api.py`
- `app/services/meta_scheduling.py`
- `app/services/scheduler.py`
- `app/services/calendar_service.py`
- `app/services/review_service.py`
- `app/services/prompt_agent.py`
- `app/services/comfy_engine.py`
- `app/static/first-use.js`
- `app/static/visuals.js`
- relevant schemas, migrations and tests.

Do not assume the issue description matches the current code exactly. Locate the real paths and report the concrete gaps you find.

Then implement the milestone as a **small number of cohesive changes/commits**, not one micro-PR per bug.

Do not claim production readiness until a real Meta E2E is manually verified.

## Part 1 — Publication/distribution model

The current `Post.status == SCHEDULED` and `Post.external_id` are overloaded.

Refactor toward explicit separation between content/review state and destination/distribution state.

The implementation may use names that fit the existing codebase, but must provide a durable destination record concept that can represent:
- post/profile;
- provider/platform;
- ProviderConnection / concrete Facebook Page;
- remote object ID;
- intended schedule;
- provider-confirmed schedule;
- state such as UNSCHEDULED / LOCAL_PLANNED / REMOTE_SCHEDULED / PUBLISHING / PUBLISHED / FAILED / UNKNOWN / CANCELLED;
- permalink if known;
- last reconciliation timestamp/error.

Publication operations must become append-only history for operations such as:
- SCHEDULE
- RESCHEDULE
- PUBLISH_NOW
- PUBLISH
- CANCEL
- RECONCILE

Do not keep a design where one mutable row is the only history for `post_id + platform`.

Preserve existing data with an additive migration. Do not destroy the user's local database.

Important semantic rule:
**"Remove from plan" must not turn an otherwise approved piece of content into REJECTED.**

Keep compatibility adapters where needed while migrating current code.

## Part 2 — Meta Planner becomes provider truth after approval

For a Facebook post that is APPROVED and given a time:

- schedule it natively on the selected Facebook Page;
- persist the concrete remote ID;
- verify the response;
- reconcile it using a Meta read path before showing a strong "Scheduled on Facebook" state;
- do not require a second normal-user action like "schedule also on Facebook".

Implement the read/reconciliation path for scheduled Page posts so that:
- Content OS can detect a time changed in Meta Business Suite;
- Content OS can detect deletion/publication;
- local state mirrors provider truth;
- mismatches become UNKNOWN/ERROR/reconciliation state, not silent success.

Calendar actions for a remote scheduled object:
- reschedule -> same remote object;
- publish now -> same remote object;
- cancel/unschedule -> remove/unschedule the same remote object;
- never blindly create a second provider post after an ambiguous write.

Local-only calendar planning remains valid for drafts/editorial slots before approval and must be visibly distinct.

Pin an explicit supported Meta Graph API version rather than relying on an unversioned default.

Validate the correct Meta payload for scheduled text and single-image Page posts in the selected Graph version. Do not guess: use current official Meta behavior or existing verified repository tests/contracts where available.

## Part 3 — Mandatory LM Prompt Agent for manual image generation

The current quick generator in `app/static/first-use.js` directly sends the user's textarea as `positive_prompt`. Remove this normal-user path.

New normal flow:

visual brief
-> current profile
-> BrandKit / tone / relevant campaign or post context when available
-> local LM Prompt Agent
-> validated structured generation spec
-> approved Comfy workflow/preset
-> ComfyUI

Reuse/extend `app/services/prompt_agent.py`. Do not create a second unrelated prompt-generation subsystem.

Requirements:
- normal user input is called a brief/intent, not a raw prompt;
- LM Studio/local planner model is mandatory for normal generation;
- if the LM is unavailable, fail clearly and do NOT pass the brief straight to Comfy;
- preserve stateless behavior between generations;
- manual and autonomous generation should share the same prompt contract where practical;
- the Prompt Agent must not modify/rewire Comfy workflows;
- server-side validation remains the trust boundary;
- GPU/resolution limits remain enforced server-side.

Persist/debug:
- `user_brief`;
- `final_positive_prompt`;
- `final_negative_prompt`;
- prompt-agent model/version;
- workflow/preset;
- seed;
- context/additional-instruction sources;
- allowed generation settings.

Technical positive/negative prompts, seed, sampler, scheduler, steps and CFG should not be editable in the normal operator surface. Keep them in advanced/admin or read-only diagnostics.

Add regression tests proving:
- brief A cannot leak into generation B;
- direct raw brief -> Comfy bypass is impossible in the normal API;
- LM unavailable causes explicit failure, not raw fallback;
- current profile/BrandKit context is included;
- final prompt/debug metadata is stored.

## Part 4 — Review and Calendar product semantics

Do not build another separate Review queue.

Manual posts and autonomous ReviewOptions may keep different provenance internally, but the operator should experience one Review surface and one lifecycle.

Audit and improve the current UI so basic operator tasks are complete:
- preview;
- approve;
- edit;
- reject;
- set/change date and time;
- publish now;
- cancel/unschedule;
- delete/archive where appropriate;
- duplicate where appropriate;
- see provider-sync state;
- see actionable provider error;
- refresh/reconcile.

Replace any browser `prompt()` time entry used as final UX with a normal picker/popover/drawer interaction.

Calendar must clearly distinguish:
- editorial/local plan;
- waiting for review;
- approved but unscheduled;
- confirmed Meta schedule;
- published;
- provider mismatch/problem.

Do not make Research/Ads/Comfy heavy calls a prerequisite for simply opening Review/Calendar.

## Part 5 — Tests and acceptance

Add or update tests around the new durable state model.

Automated tests must cover at minimum:
- Meta text schedule;
- Meta single-image schedule;
- reschedule same remote object;
- publish-now same remote object;
- cancel same remote object;
- ambiguous response -> UNKNOWN, no blind retry;
- provider reconciliation after changed remote time;
- provider reconciliation after remote deletion/publication;
- migration preserves current posts/attempts;
- unscheduling does not mark content REJECTED;
- manual visual brief always passes through Prompt Agent;
- Prompt Agent stateless regression;
- profile switch cannot silently change the Facebook destination;
- reload/persistence retains distribution state.

Do not make CI call the real Facebook account.

At the end, provide a **manual live E2E checklist** for the culinary Facebook Page:
1. publish text now;
2. generate image from a natural-language brief;
3. publish image now;
4. schedule text and verify in Meta Planner;
5. schedule image and verify in Meta Planner;
6. reschedule in Content OS and verify same Meta object;
7. reschedule in Meta and sync back;
8. publish scheduled post now;
9. cancel another scheduled post;
10. restart Content OS and confirm state persists.

## Scope discipline

Do NOT:
- redesign the entire product;
- implement Video Studio;
- implement Ads expansion;
- add decorative dashboards;
- add another competing scheduler/review model;
- expose more Comfy technical controls to normal users;
- create a large number of tiny PRs/issues.

If the full milestone is too large for one safe implementation pass, finish the most coherent vertical slice first:
**durable distribution state + Meta reconciliation + mandatory Prompt Agent**, with migrations and tests, and clearly list remaining work.

## Deliverables

1. Concise audit of current code and root causes.
2. Implementation with additive migrations.
3. Regression/integration tests.
4. Updated `docs/CORE_DAILY_WORKFLOW_V1.md` only if implementation decisions require it.
5. One cohesive PR for the completed slice (or at most a very small number if an actual dependency boundary requires it).
6. PR description must separate:
   - implemented;
   - CI verified;
   - requires local UI verification;
   - requires real Meta E2E.
7. Manual live acceptance checklist.

Primary success criterion:
**A normal operator can create/generate, review, schedule/publish and manage Facebook content while Content OS and Meta agree about the same remote object, and image generation never requires prompt-engineering knowledge.**
