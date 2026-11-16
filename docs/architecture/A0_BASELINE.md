# A0 — Architecture baseline and agent-safe code changes

Status: **in progress**. Source baseline: `dev` at `ab9718bae0f421681c7ca1f0612e1f7349a5bdee` (2026-11-16).
This is a characterization document, not a refactor approval.

## Confirmed architecture map

```mermaid
flowchart TD
  UI["Jinja dashboard + static JS/CSS"] --> API["FastAPI app/main.py"]
  API --> GUARD["TenantScopedRoute + workspace_scope"]
  API --> SERVICES["Existing app/services modules"]
  API --> RESEARCH["Existing app/research modules"]
  SERVICES --> DB["SQLAlchemy models / SQLite default"]
  SERVICES --> PROVIDERS["Provider adapters / external APIs"]
  SERVICES --> PIPELINE["ContentSession + PipelineJob"]
  PIPELINE --> REVIEW["ReviewOption / Human Review"]
  REVIEW --> PUBLISH["Publication service / attempts / reconciliation"]
  API --> LOOPS["Lifespan / background loops"]
  LOOPS --> SERVICES
```

The diagram shows ownership and major integration points, not every call edge. `app/main.py` also defines startup recovery and loops; `app/models.py` holds canonical ORM models.

## Domain ownership (current code, not a proposed rewrite)

| Domain | Canonical owner / entry | Critical contract |
| --- | --- | --- |
| HTTP/API | `app/main.py` | URL/method/schema/status compatibility |
| Workspace authorization | `app/services/tenancy.py`, `workspace_scope.py`, `TenantScopedRoute` | Membership and resource ownership |
| Orchestration | `content_runs.py`, `job_queue.py`, `job_runner.py`, `autonomy.py` | Durable ContentSession/PipelineJob |
| Research | `app/research/`, `strategy_engine.py` | Traceable signals, profile scope |
| Media and QA | `library_indexer.py`, `media_bridge.py`, `quality_orchestrator.py` | Media provenance and verified QA |
| Review | `review_service.py` | Explicit human approval |
| Publishing | `publication_service.py`, `distribution_service.py`, `publisher.py` | Idempotent attempts, UNKNOWN reconciliation |
| Providers | `app/providers/`, `provider_connections.py` | Permissions, secrets, write restrictions |
| Data/schema | `app/models.py`, `app/database.py`, `db_migrations.py` | Stable ORM metadata and migration history |
| UI | `app/templates/dashboard.html`, `app/static/` | One event owner; canonical UI spec |

## Reproducible inventory

Run from repository root:

```bash
python scripts/architecture_inventory.py > architecture-inventory.json
python -m pytest -q tests/test_architecture_contract.py
bash scripts/codex_check.sh
```

The inventory is deterministic for a given source tree, read-only and safe for Codex. It captures routes, route guard classes, response models, module imports and line counts. It is **not** an exhaustive call graph or an authorization proof. Do not infer unused code from import counts.

## API extraction gate

Before moving a route from `main.py` to an `APIRouter`:

1. Record the exact method/path/name, response model, status code, dependencies and error behavior.
2. Verify route class after `include_router`; **do not assume** the parent app route class protects the child router.
3. Add explicit cross-workspace access tests for the affected resources, including unauthorized reads and writes.
4. Verify unchanged OpenAPI contracts and existing downstream side effects.
5. Run targeted tests, full check and CI. Do not merge on code review alone.

## Rules for the future coding agent

- Read `AGENTS.md`, active milestone and relevant domain contract first.
- Locate the canonical owner using the inventory, then inspect callers, tests and side effects.
- State task scope, invariants and expected tests **before** modifying files.
- Never create parallel models, queues, UI state owners or provider write paths.
- Never autonomously merge with red CI or assume provider/GPU acceptance from mocks.
- On ambiguity in publishing, tenancy, approval, identity or destructive migrations: stop and request review.
- If a task grows past 8–10 files or roughly 500–700 changed lines, stop and reassess scope.

## Open A0 verification

- Inventory output and test execution on a fresh checkout: **not yet verified**.
- Actual full call graph, CSS/JS runtime ownership and endpoint-specific error contracts: **not yet complete**.
- CI and Windows-local E2E status for this branch: **not yet verified**.
- This work must remain a draft until those checks pass.
