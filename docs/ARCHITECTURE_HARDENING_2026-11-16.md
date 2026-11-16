# Content OS — Architecture Hardening / Developer Handoff

Status: PROPOSAL / REVIEW REQUIRED — 2026-11-16
Baseline: dev @ ab9718bae0f421681c7ca1f0612e1f7349a5bdee
Owner decision: prioritize architecture over feature development today.
This document is a proposed temporary architecture workstream, not an automatic replacement for docs/CURRENT_MILESTONE.md. AGENTS.md milestone governance still applies. No implementation authorized by this document alone.

## Goal and non-goals

Goal: make the existing Content OS maintainable and understandable to an incoming full-stack engineer while preserving behavior and safety.

Non-goals: rewrite from scratch; introduce microservices, a second orchestration engine, another state model, a new frontend framework, or a broad UI redesign; add features; switch databases without evidence.

## Verified repository inventory (dev snapshot)

- 325 tracked files; 174 Python files, including 78 app/services Python files and 56 test Python files.
- app/main.py: 2,942 lines; approximately 177 HTTP route decorators, startup loops, app initialization, tenant route guard, preview auth and API endpoints.
- app/models.py: 919 lines; multiple domain model families in one module.
- app/static/app.js: 1,749 lines; UI event ownership and global bridge exports require attention.
- app/templates/dashboard.html: 920 lines.
- app/services/db_migrations.py: 469 lines; 17 numbered migrations; SQLite-oriented introspection using PRAGMA.
- Existing separation: app/services, app/research, app/providers; do not duplicate these.
- .github/workflows/ci.yml and scripts/codex_check.sh run compile, JS syntax, Python tests and smoke checks; some unittest/pytest execution may overlap.
- Critical background loops in main.py (scheduler, Meta reconciliation, autonomy, master archive, Telegram Review) catch broad exceptions and silently pass.
- app.router.route_class = TenantScopedRoute implements a cross-cutting access guard. Router extraction MUST preserve equivalent enforcement for every protected API route.
- Existing frontend duplication audit: docs/ui/FRONTEND_DEDUP_AUDIT_2026-11-13.md; do not confuse file size with proven duplicate behavior.
- Actual Windows GPU/provider/large-media acceptance cannot be inferred from cloud CI.

## Architecture boundaries to preserve

1. ContentSession/PipelineJob and Content Run remain the canonical orchestration state; Rolling Autonomy is another entry mode, not another pipeline.
2. Human Review is the approval boundary. No implicit external publish/schedule or Ads writes.
3. Workspace/Profile/ProviderConnection isolation, ownership checks and roles remain enforced.
4. PublicationAttempt and reconciliation preserve idempotency; UNKNOWN external outcomes are not blindly retried.
5. Identity, provenance, licensing, compliance and destination-specific policy checks remain intact.
6. Existing services own business logic; HTTP routers only validate, authorize, map errors and call services.
7. Durable state belongs in the backend, not browser-only UI.

## Target modular structure (illustrative, not a mandate to create all files)

```text
app/
  main.py                    # app assembly only
  api/
    dependencies.py          # tenant context, shared request dependencies
    routers/
      profiles.py
      content_runs.py
      review.py
      library.py
      providers.py
      publishing.py
      campaigns.py
      system.py
  runtime/
    lifespan.py              # startup/recovery and shutdown orchestration
    workers.py               # supervised loops with durable error reporting
  models/                    # later, only with safe import/metadata migration
  services/                  # reuse current canonical services
  research/                  # retain existing provider/research modules
  providers/                 # retain existing adapters
```

Avoid introducing a second service layer just to move code. Keep URLs, methods, request/response schemas, dependency injection and status codes unchanged during extraction.

## Priority risk register

| Priority | Finding | Risk | Required control |
| --- | --- | --- | --- |
| P0 | Monolithic main.py and cross-cutting security route class | Router extraction can accidentally bypass tenant checks | Contract tests: endpoint inventory and cross-workspace unauthorized access, including routes without explicit tenant dependency |
| P0 | Silent worker exception handlers | Background work can stop while UI appears healthy | Structured logs, persistent last-failure/last-success status, safe backoff and surfaced diagnostics; no swallowed exceptions |
| P0 | No verified real workstation golden-path acceptance | Green CI does not prove complete autonomous workflow | Deterministic fake-provider E2E plus separate Windows/ComfyUI/Meta real acceptance |
| P0 | Fast successive changes to central frontend/backend files | Regressions and competing owners | Freeze unrelated feature changes, ownership map, one coherent slice at a time |
| P1 | app.js and legacy UI interaction ownership | Duplicate event/state ownership | Trace loaded JS and actual handlers; migrate only proven overlaps with browser tests |
| P1 | Monolithic models.py and manual migrations | Harder schema evolution and risky data changes | Map model relationships and migration history; backup/restore and old-database upgrade tests before considering Alembic |
| P1 | Multiple open overlapping branches/PRs | Stale assumptions and conflicting work | Inventory, classify merge/close/draft; no automatic closure |
| P1 | Documentation spread across many files | Onboarding confusion | Canonical architecture map, module ownership matrix, ADR index and developer runbook |

## Proposed implementation sequence (each slice separately approved)

### A0 — Baseline and characterization (read-only + tests)

- Capture route inventory: method, path, name, auth/tenant requirements, response schema and relevant error codes.
- Capture import/call graph for main.py, models.py, services and loaded JS/CSS.
- Identify module ownership and actual duplicated responsibilities (not just similarly named files).
- Add characterization tests for tenant guard and API route registration before extraction.
- Record test timings and CI status; distinguish fake-provider from real provider acceptance.
- Deliver a short architecture map and risk matrix.

Acceptance: existing behavior documented and tests reproducible; no product behavior changes.

### A1 — Background runtime and observability

- Extract existing startup/recovery/loops with no scheduling semantic changes.
- Replace silent catches with structured error logging and persistent worker health; preserve cancellation and safe retry semantics.
- Expose operator-safe health state and Developer diagnostics without leaking credentials.
- Verify worker exceptions, restart/recovery, shutdown and no duplicate execution.

Acceptance: every critical loop failure is diagnosable and recoverable without silently failing.

### A2 — API modularization, incremental

- Confirm FastAPI route_class enforcement for APIRouter/include_router paths in a targeted security test before moving any endpoint.
- Extract one low-risk route family, retaining URL/method/schema/status/permissions and side effects.
- Compare pre/post OpenAPI path-method set and authorization behavior.
- Repeat by domain in small PRs; do not mass-migrate 177 routes.

Acceptance: zero removed or added API contracts unintentionally, no tenancy bypass, relevant tests green.

### A3 — Frontend ownership consolidation

- Reuse docs/ui/FRONTEND_DEDUP_AUDIT_2026-11-13.md.
- Inventory actual event handlers, global exports, state writers, CSS ownership and dynamic DOM.
- Move one verified feature owner at a time out of app.js, without redesign.
- Validate desktop >=1440px, mobile ~390px, console, keyboard, navigation, Review and Library.

Acceptance: no duplicated owner for touched feature and no UI regression.

### A4 — Data model/migration readiness

- Document canonical models, relationships, transactional ownership and schema migration path.
- Test migration from a sanitized older database copy, backup/restore, idempotency and rollback strategy.
- Decide on model-package split and Alembic separately after evidence, not by file size.

Acceptance: existing databases upgrade safely, no duplicate ORM metadata or altered data.

### A5 — Developer onboarding and final gate

- Architecture overview, module ownership matrix, dataflow diagrams, API contracts, environment separation, startup/debug instructions, ADRs and known risks.
- Fresh-clone developer runbook: setup, tests, fake-provider workflow, UI preview, local-only acceptance.
- Handoff task: incoming engineer changes one bounded feature without editing unrelated files.

Acceptance: another engineer can locate ownership, run the system, reproduce tests and make a safe bounded change.

## PR discipline

- One slice / one PR, base from fresh dev; scope freeze and 500–700 changed-line / 8–10-file checkpoint.
- CI is final validation, not the debugger. Reproduce locally, fix root cause, run targeted checks, then CI.
- Never merge red CI without explicit user acceptance of unrelated failure.
- No architecture refactor may bypass review, tenancy, publication safety or provider write restrictions.
- If the current milestone is not formally updated to include this workstream, each out-of-milestone implementation requires explicit approval.

## Suggested first implementation ticket

A0: characterize current API route inventory and tenant guard, add regression tests demonstrating all existing protected routes remain protected when included from APIRouter. No endpoint moves yet. Deliver an evidence-based migration map. 
