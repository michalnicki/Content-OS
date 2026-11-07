# Rolling Autonomy v1

Updated: 2026-11-07
Status: PROPOSED NEXT MILESTONE. Do not activate until Core Daily Workflow v1 / issue #75 passes its live acceptance gate.

## Why this milestone exists

Content OS already contains most of the technical stages required for autonomous content production:

- ContentSession + PipelineJob orchestration;
- Research collection and normalized ResearchSignal records;
- Trend Engine / trend assessment;
- owned-performance ingestion and theme classification;
- Strategy Engine using trends, owned performance and Review feedback;
- Session Planner and EditorialSlot persistence;
- Creative Planner;
- existing-media selection and fixed-workflow ComfyUI generation;
- Quality / Vision / generative QA;
- Copy Agent;
- Review feedback and revision sessions;
- rolling-autonomy primitives such as create_cycle() and ensure_replenishment();
- durable Meta distribution lifecycle from Core Daily Workflow v1.

The next problem is therefore not "add more AI agents". The next problem is to make these existing stages behave as one reliable, restart-safe, bounded and understandable autonomous loop.

North-star operator experience:

research / performance refresh
-> strategy
-> fill future calendar gaps
-> plan creative
-> select or generate media
-> quality gate
-> image-aware copy
-> Review
-> human decision
-> native provider schedule
-> performance / Review feedback
-> next replenishment

The human remains the approval gate. v1 does not auto-approve content.

## Activation gate

Do not start implementation of this milestone until Core Daily Workflow v1 passes real-provider acceptance for the culinary Facebook profile.

Required inherited guarantees:
- Library / composer / Calendar basic CRUD is usable;
- native Meta scheduling and bidirectional reconciliation work;
- publish-now and cancel preserve correct local/provider state;
- Prompt Agent is mandatory for normal generation;
- manual asset usage is never blocked merely because AI analysis rejected or has not analyzed the asset;
- Review is one coherent operator surface.

If those guarantees are not true, fix #75 first instead of expanding this milestone.

## Product objective

After enabling autonomy for one profile, the operator should not manually trigger Research, Strategy, Planning, Media, Quality or Copy stages.

Content OS should keep a bounded configurable amount of future content ready for Review and, after explicit human approval, hand the approved item to the normal provider-native scheduling lifecycle.

Autonomy and publishing remain independent controls:
- autonomy OFF: no new autonomous cycles;
- autonomy ON + publishing OFF: system may prepare Review items but cannot external-write;
- autonomy ON + publishing ON: approved content may be scheduled through the tested provider lifecycle.

## Existing foundations to reuse, not rebuild

Reuse and harden:
- app/services/autonomy.py
- app/services/job_queue.py
- app/services/job_runner.py
- app/services/strategy_engine.py
- app/services/session_planner.py
- app/services/creative_planner.py
- app/services/media_bridge.py
- app/services/media_worker.py
- app/services/quality_orchestrator.py
- app/services/copy_agent.py
- app/services/review_service.py
- app/services/distribution_service.py

Do not introduce a second orchestration system.

## 1. Rolling replenishment must fill gaps, not blindly append cycles

Current planning primitives can create a full horizon after the latest existing slot. That is not sufficient for production autonomy.

Target behavior:
- define a profile-level future coverage target, default 21 days;
- inspect the actual target window from now through now + coverage target;
- count only viable future content, excluding cancelled/rejected/error/archive states;
- preserve manual, approved and already provider-scheduled items;
- fill missing coverage inside the target window rather than blindly appending another 30-day block;
- respect daily_post_cap, allowed formats, audience timezone and existing occupied times;
- never create duplicate slots for an already-covered date/intent;
- existing future coverage pushes or suppresses replenishment appropriately;
- one active/recent cycle per profile; no duplicate autonomous cycles.

The target is "keep the next N days healthy", not "generate another 30 days whenever coverage is low".

## 2. Reliable autonomous session lifecycle

A ContentSession must be resumable and auditable.

Required:
- explicit lifecycle for QUEUED / RUNNING / WAITING_EXTERNAL / WAITING_FOR_HUMAN / DONE / ERROR / CANCELLED;
- restart recovery for jobs left RUNNING or WAITING_EXTERNAL;
- stage/job idempotency;
- no duplicate Comfy jobs, Review options, slots or Posts after retry/restart;
- bounded retries only where retry is safe;
- ambiguous external writes remain UNKNOWN and never auto-retry;
- failed critical stages stop dependent work;
- non-critical per-slot gaps may continue without killing unrelated slots;
- operator can cancel/pause an autonomous session without corrupting accepted work;
- System shows the current stage, failed job and actionable error.

## 3. Intelligence refresh is independent from production cycles

Research/performance refresh should not exist only as a side effect of generating content.

Required:
- refresh owned Meta performance on a bounded cadence;
- refresh configured Research providers independently;
- keep provider provenance, timestamps, confidence and source links;
- continue using the deterministic Trend Engine before Strategy;
- stale/noisy signals decay and single-source noise does not become "trend";
- no new Research providers are required by this milestone;
- if a provider is unavailable, record the missing evidence rather than inventing data.

A content cycle consumes the latest valid intelligence snapshot.

## 4. Strategy and plan must be explainable and bounded

Reuse Strategy Engine rather than adding a new LLM strategist.

Required:
- strategy snapshot persisted per ContentSession;
- strategy uses owned performance, assessed trends, Review feedback and verified calendar context;
- maintain exploration so one temporary winner cannot monopolize the plan;
- enforce theme diversity and repetition limits;
- preserve explicit rationale / evidence references per EditorialSlot;
- plan only supported formats for the profile;
- unavailable production lines, e.g. Reel without a proven pipeline, must not be planned;
- planning must never overwrite manual operator content.

Review/Analytics should be able to answer:
- why this topic;
- why this format;
- why this date/time;
- which evidence influenced it;
- whether confidence is low / medium / high.

## 5. Media acquisition must be automatic but conservative

Two supported production paths remain:

### Existing-media profile
- query Library using the Creative Planner visual concept;
- use Vision metadata / semantic retrieval where available;
- rank relevance + quality + diversity + recent-use penalty;
- avoid near-duplicates and recently reused assets;
- if coverage is weak, mark MEDIA_GAP rather than forcing unrelated media.

### Fixed-Comfy generative profile
- one approved fixed workflow;
- one Prompt Agent batch per bounded generation session;
- queue only the candidates required by planned slots;
- serialize LM Studio / Comfy GPU handoff;
- collect outputs automatically;
- no arbitrary workflow routing;
- no unbounded "generate 100 because we can" behavior in this milestone.

Manual asset selection remains authoritative and is not blocked by AI Quality.

## 6. Quality gate before Review

Autonomous output must earn its way into Review.

Required:
- Vision/quality metadata generated when needed;
- relevance to the actual slot;
- generative QA where configured;
- hard rejects never reach normal Review as recommended options;
- top candidates limited to a useful number, normally <=3;
- duplicate/similar options collapsed where possible;
- QUALITY_GAP is explicit and actionable;
- one failed asset must not corrupt the whole session.

Quality controls autonomous recommendations. It does not prohibit an operator from manually using an asset.

## 7. Copy must use final media + strategy context

Copy is generated after the actual media candidate is known.

Required context:
- Profile / BrandKit / tone;
- actual Vision description/tags of selected media;
- EditorialSlot objective, format and rationale;
- relevant Research evidence;
- language/region;
- existing copy only when explicitly refining it.

Required behavior:
- no cross-job prompt leakage;
- no invented factual claims;
- errors are visible as COPY_GAP / actionable state;
- autonomous copy remains editable in Review.

## 8. Review is the only routine human gate

The intended daily workflow becomes:

Content OS works
-> Review asks for decisions
-> operator approves / rejects / edits / requests more-like
-> Content OS continues.

Each autonomous Review item should expose:
- actual media;
- copy;
- platform;
- intended date/time;
- objective;
- concise rationale;
- evidence/trend source summary;
- QA score / warning;
- provenance: autonomous vs manual;
- up to three useful variants when available.

Actions:
- Approve;
- Reject;
- edit copy;
- replace media;
- More like this / regenerate where supported.

Review feedback must remain durable Strategy input.

No auto-approval in v1.

## 9. Approval must immediately continue through the proven distribution lifecycle

After approval:
- materialize one Post only once;
- preserve the chosen media/copy/version;
- if Facebook has a publishing time and publishing permission is enabled, schedule the native Meta object;
- use PostDistribution / PublicationOperation from Core Daily Workflow v1;
- no second "schedule on Facebook" step;
- if publishing is disabled, retain approved content without external write;
- ambiguous provider result -> UNKNOWN/reconcile, never duplicate retry.

This milestone must reuse the distribution contract. It must not create another scheduler.

## 10. Autonomy controls and operator visibility

Per profile expose a minimal control plane:
- Autonomy ON/OFF;
- Publishing ON/OFF remains separate;
- future coverage target;
- current coverage;
- current autonomous session / stage;
- last intelligence refresh;
- next replenishment reason;
- blocking dependencies/errors;
- Run cycle now / retry safe failed stage where appropriate;
- cancel/pause current cycle.

Do not expose low-level model/queue internals in normal daily UX.

## 11. Feedback loop

The next cycle must demonstrably consume results of the previous one.

Inputs already available and to be verified end-to-end:
- ReviewFeedback;
- latest owned PerformanceSnapshot per provider object;
- Trend Engine assessment;
- business signals where present and confidence-gated.

Required:
- persist the strategy snapshot used for each cycle;
- preserve evidence enough to compare cycle N vs N+1;
- surface a concise "what changed and why" summary;
- low sample size must preserve exploration instead of pretending confidence.

This milestone does not require sophisticated ML training or custom model fine-tuning.

## 12. Scheduling/cadence

The autonomous system needs a deterministic cadence, not permanent busy-loop generation.

Required behavior:
- intelligence refresh can run independently on a configured cadence;
- replenishment checks coverage periodically;
- production cycle starts only when coverage is below target and no conflicting cycle exists;
- background Library indexing runs only when appropriate and does not starve active production;
- operator-triggered "Run now" uses the same durable pipeline as scheduled replenishment.

Exact production cadence should remain configurable and conservative during local validation.

## 13. Definition of Done

This milestone is not complete because a single autonomous session can be manually kicked through stages.

Production-ready requires:

1. Enable autonomy on one culinary test profile.
2. Start below the configured coverage target.
3. System independently refreshes available intelligence.
4. Exactly one ContentSession is created.
5. Strategy is persisted with evidence/rationale.
6. Planner fills only missing future coverage inside the target window.
7. Media is selected/generated without manual stage triggers.
8. Quality filters candidates and exposes gaps rather than forcing weak output.
9. Copy is written from final media + strategy/research context.
10. Review receives usable items without manual pipeline intervention.
11. Reject one item; feedback persists and no Post is created.
12. Edit one item; edited version is what continues.
13. Approve one item; exactly one Post is materialized and native Meta schedule is created when publishing is enabled.
14. Restart Content OS mid-cycle; the cycle resumes without duplicate slots/jobs/assets/posts/provider writes.
15. Disable autonomy; no new cycle starts.
16. Re-enable autonomy while coverage is healthy; no unnecessary cycle starts.
17. Reduce future coverage below target; exactly one replenishment cycle starts.
18. Next strategy consumes Review/performance/trend evidence from previous work and records what changed.
19. System Health clearly reports any model/provider/media blocker.
20. Local/provider state survives restart.

Only after this passes should we consider increasing the amount of autonomous content produced at once.

## Explicitly outside this milestone

OUTSIDE CURRENT/NEXT MILESTONE unless separately approved later:
- Video Studio / NLE implementation;
- autonomous 100-image batch factories;
- new dynamic ComfyUI workflow routing;
- autonomous approval with no human Review;
- Ads automation expansion;
- new social-provider expansion solely for feature count;
- Campaign Core redesign;
- landing-page/web builder;
- model fine-tuning / custom training;
- large UI showcase modules.

These may remain future product directions, but they must not displace rolling-autonomy fundamentals.

## Recommended implementation slices

Milestone is the planning unit. Keep PR count small.

Suggested cohesive slices:

1. **Autonomy control + exact coverage replenishment + recovery**
   - gap-based target-window planning;
   - session/job restart recovery;
   - duplicate prevention;
   - operator controls / System visibility.

2. **Autonomous production hardening**
   - intelligence cadence;
   - media selection/generation;
   - quality gaps;
   - media-aware copy;
   - no manual stage triggers.

3. **Review -> distribution -> learning loop**
   - one Review gate;
   - approval continues through native Meta distribution;
   - durable feedback;
   - strategy change explanation;
   - full restart/replenishment E2E.

Do not create one PR per papercut.
