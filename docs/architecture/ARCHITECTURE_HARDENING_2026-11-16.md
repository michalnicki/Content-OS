# Architecture hardening and developer handoff (audit baseline, 2026-11-16)

Status: AUDIT + PROPOSED EXECUTION PLAN; documentation only. No production code changes. Snapshot: `dev` at `ab9718bae0f421681c7ca1f0612e1f7349a5bdee`. This audit supplements, but does not override, `AGENTS.md`, `docs/CURRENT_MILESTONE.md`, and current domain/UI contracts.

## Decision and priorities

The operator explicitly prioritizes architecture hardening over net-new features today, preparing Content OS for professional full-stack onboarding and safer long-term development. This is a temporary explicitly approved deviation from the active Rolling Autonomy feature sequence, **not** authorization for an unbounded rewrite. Freeze new product scope during the architecture review. Separate review/approval for each implementation slice. Preserve every current product contract and feature.

**Goal:** make each responsibility discoverable, keep one canonical owner for each behavior and durable state, and make failures diagnosable. **Not the goal:** more files for their own sake, a new framework, new engine, replacement frontend, or parallel architecture.

## Evidence inventory

- Repository tree: 325 tracked blob files, 174 Python files, 56 test files; `app/services/` already contains 78 Python modules; `app/research/` and `app/providers/` are separately organized.
- `app/main.py`: 2,942 lines (~136 KB); 177 `@app` HTTP endpoint decorators, alongside app initialization, lifespan, five background loops, preview auth middleware, tenant scoping, and startup data recovery.
- `app/models.py`: 919 lines (~60 KB), mixing workspace, provider, jobs, content, assets, advertising, identity, publishing and other ORM models.
- `app/services/db_migrations.py`: 469 lines, 17 registered custom migrations. Startup executes `Base.metadata.create_all(bind=engine)` then `db_migrations.apply(engine)`.
- Frontend: `app/static/app.js` 1,749 lines (~101 KB), `app/templates/dashboard.html` 920 lines (~69 KB), `app/static/command-center.js` 409 lines. Previous dedicated audit `docs/ui/FRONTEND_DEDUP_AUDIT_2026-11-13.md` documents duplicate event ownership, monkey-patching, legacy CSS collisions; PRs #162-166 have subsequently addressed some issues. Do not assume their findings are all still live without rechecking.
- Background loops `_scheduler_loop`, `_meta_reconcile_loop`, `_autonomy_loop`, `_master_archive_loop`, `_telegram_review_loop` in `main.py` catch and silently discard exceptions. Startup health reports exist but a persisted heartbeat/last failure for every loop was not established by this audit.
- `main.py` sets `app.router.route_class = TenantScopedRoute`, which enforces workspace ownership for API paths. Extracting routes into `APIRouter` instances **may change guard application**. Do not migrate endpoints until route-level tenant coverage is proven for the resulting router registration.
- CI `.github/workflows/ci.yml` covers compile, Node syntax, unittest, pytest, browser UI smoke, and API smoke. Cloud validation does not establish live Windows/RTX/ComfyUI/LM Studio/Meta/Drive behavior.
- Successive Command Center PRs #168-173 repeatedly touched `app/main.py`, `dashboard.html`, `advisor.py`, and the same JS/CSS. This is a churn/regression risk, not proof that all six changes were invalid.
- Open PRs at audit: #186 (creative-studio direction docs), #182 (local Codex worker), #180 (cloud chat providers). Avoid overlapping implementation; review stale drafts separately.

## Canonical responsibility map (current owner -> desired boundary)

| Area | Current canonical owner / evidence | Desired modular boundary | Hard invariant |
|---|---|---|---|
| Entrypoint/API | `app/main.py`, `app/services/*` | slim app composition; domain `APIRouter` modules; shared auth dependencies | same paths, methods, schemas, status codes, tenancy |
| Identity/tenancy | `services/tenancy.py`, `services/workspace_scope.py`, `TenantScopedRoute` | single reusable auth/context/ownership enforcement | no cross-workspace/profile access; role restrictions |
| Content Run | `services/content_runs.py`, `job_queue.py`, `job_runner.py`; `ContentSession` and `PipelineJob` | existing orchestration remains sole source of durable run state | no parallel job engine |
| Research/Strategy | `app/research/`, `strategy_engine.py` | typed/validated inputs and output contracts; provenance | no invented research or cross-profile leakage |
| Media/ComfyUI | `library_indexer.py`, `comfy_*.py`, `media_bridge.py` | provider adapters and bounded jobs | one approved fixed STILL workflow for AI creator |
| Review | `review_service.py`, `ReviewOption` | single approval authority; version-aware rechecks | Human Review before external writes by default |
| Publication | `publication_service.py`, `distribution_service.py`, `publisher.py`, `PublicationAttempt` | explicit scheduling/operation/unknown reconciliation boundaries | idempotency; no blind retry of ambiguous provider writes |
| Background work | five lifespan loops and canonical job queue | one lifecycle supervisor + tracked worker health, not another queue | no silent failure, safe retry/backoff |
| DB | `models.py`, `db_migrations.py`, `database.py` | modular domain models under single SQLAlchemy Base and one migration history | zero loss of existing user data |
| Frontend | app shell + screen CSS/JS and `app.js` | single state/event/style owner per screen | visual behavior and operator workflow preserved |

## Risk-ordered implementation slices (each separately scoped)

### A0: freeze + baseline contracts (first, no behavior change)

1. Record current dev SHA, routes (`path, methods, name, response model, dependency/security behavior`), schema/migration revision, worker list and current loaded JS/CSS.
2. Establish tested contract/ownership map for `TenantScopedRoute` and API endpoints: authorized access, invalid workspace, foreign profile/post/asset/run IDs, unprivileged mutation, missing actor, and unknown route.
3. Capture known-good fake-provider pipeline: Content Run -> Quality/Copy -> Review -> approve -> scheduler -> fake publish/unknown reconciliation as supported by existing fixtures; do not claim live integration from mocks.
4. Baseline local checks; attach evidence and failures. Do not modify product just to make a stale UI expectation pass.

Acceptance: precise baseline report that a new developer can repeat, with actual failures distinguished from untouched known limitations.

### A1: worker observability (P0, minimal targeted behavior change)

- For each of the five loops, replace only silent blanket catches with structured exception reporting and a durable/inspectable heartbeat/last-success/last-failure mechanism using an existing canonical health model or a small extension, not a second orchestration engine.
- Make failures visible in System Health/Developer diagnostics; retain exception isolation, cancellation propagation, and bounded retry/backoff.
- Avoid sensitive data in errors and prevent alert storms; explicitly exercise DB failure and restart recovery.
- Tests: one failing cycle does not kill app; last failure visible; loop recovers after transient error; no external write repeated on ambiguous failure.

Acceptance: failing workers are observable without breaking startup, isolation, publishing safety or normal operation.

### A2: API extraction, one small domain first (P0/P1)

- Start with a low-risk isolated group (e.g., system read-only/status routes), **not** publishing, OAuth or Review.
- Introduce app composition/router registration minimally. Do not move logic into routes: routes parse request and call existing canonical services.
- Preserve `TenantScopedRoute` behavior for every included router; **do not assume app.router.route_class is inherited by routers**. Before and after extraction, programmatically enumerate routes and verify same method/path/status/auth/tenant behavior including negative access cases.
- One domain per PR; no opportunistic changes. Evaluate circular imports and route ordering (static vs parameter routes).
- Keep `main.py` entrypoint import compatibility and existing CLI/tests intact.

Acceptance: route matrix unchanged; cross-workspace regression suite, API smoke and CI green; no new service/state path.

### A3: frontend ownership and safe decomposition (P1)

- Re-run the November 13 audit against current dev; build an ownership matrix for navigation, Library, Calendar, Review, Command Center, Integrations and Settings.
- Identify shared state/event handlers and CSS overrides using actual browser behavior. Eliminate only proven duplicates, one screen per PR; do not add more global overrides or a second UI framework.
- Check desktop (~1440 px), mobile (~390 px), keyboard, error/empty/loading states and console. Keep screen screenshots and user visual acceptance.

Acceptance: one owner per event/state/style, no regression in primary workflow.

### A4: model/migration evolution plan (P1, only after characterization)

- Map ORM relationships, shared Base import requirements, schema creation order and migrations including SQLite-specific `PRAGMA` and SQL.
- Prefer modularizing **future** domain model ownership first. Do not scatter existing models before import/migration tests.
- Assess an Alembic migration path separately: baseline mapping of existing migration versions, fresh DB, upgraded DB, rollback/backup restore, SQLite & future PostgreSQL constraints. **Do not switch migration framework simply to achieve smaller files**.
- No database move, no schema rewrite, no production data conversion without backup and explicit acceptance.

Acceptance: reproducible migrations for a fresh and existing database, unchanged identity/foreign keys, no data loss.

### A5: developer handoff (P0 deliverable)

Maintain a short, up-to-date `docs/architecture/` handoff with:
- one-page context diagram (API/UI -> canonical services -> DB/jobs/adapters -> external providers);
- responsibilities and ownership matrix with actual file paths;
- request lifecycle and `ContentSession/PipelineJob` state diagram;
- authorization/Review/publish/unknown-write sequence;
- start/test/debug instructions for Windows and safe cloud preview;
- environment variable inventory **without tokens**, how real local vs fake-provider testing differs;
- migration/backup/recovery runbook and known hazards;
- annotated examples: adding a feature, new API route, domain test, provider integration;
- open risks and decisions (ADRs) with the canonical source-of-truth precedence.

Acceptance: an incoming full-stack developer can find ownership and trace one Content Run to Review and publication without relying on chat history.

## Process rules for this architecture track

- Feature freeze is limited to this architecture track; urgent blockers and security/data-loss fixes remain permissible.
- Active milestone source of truth is still `docs/CURRENT_MILESTONE.md`. Architecture tasks are explicitly operator-approved exceptions. Do not silently redefine Rolling Autonomy scope.
- One branch/one PR/one responsibility. Stop if scope exceeds roughly 500–700 changed lines or 8–10 files in an ordinary task; re-review rather than silently expanding.
- Targeted local test -> root cause -> coherent fix -> relevant browser/API checks -> push -> CI final validation. No repeated blind CI debug cycles.
- Do not auto-merge. Publishing/Ads external writes off until explicitly allowed and verified.
- Do not claim all E2E verified using cloud mocks. Real Windows/RTX/ComfyUI/provider acceptance stays separately tracked.

## Suggested work order

A0 baseline/guards -> A1 visible background failures -> A2 carefully extracted first API router -> A3 screen ownership cleanup -> A4 planned data modularization/migrations -> A5 polish onboarding/handoff. Documentation/ownership work in A5 can run alongside A0. Prioritize **tests and access control before file moves**, not arbitrary file-count reductions.

## Explicitly deferred

Creative Studio, Video Studio, Photoshop/Resolve/Premiere handoffs, new AI providers, auto-edit feasibility, broad design refresh, new worker scheduling architecture. Relevant pending PRs remain unmerged until reviewed on their own merits.
