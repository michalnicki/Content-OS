"""A0 characterization: prevent accidental loss of tenant protection during API extraction.

This is intentionally about existing behavior, not a new authorization system.
"""
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import main


def _protected_routes(app):
    return [
        route for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith("/api/")
        and route.path not in main.TENANT_GUARD_PUBLIC_PATHS
    ]


def test_all_existing_protected_api_routes_use_tenant_guard():
    routes = _protected_routes(main.app)
    assert len(routes) >= 170, "API inventory unexpectedly shrank; inspect route diff"
    unguarded = [
        (sorted(route.methods or []), route.path, type(route).__name__)
        for route in routes if not isinstance(route, main.TenantScopedRoute)
    ]
    assert not unguarded, f"Routes missing tenant guard: {unguarded}"


def test_router_extraction_requires_explicit_guard_configuration(monkeypatch):
    """Demonstrate and lock the APIRouter/include_router migration boundary.

    Do not assume app.router.route_class automatically guards routes added
    from a separately constructed APIRouter.
    """
    calls = []

    def fake_identity():
        calls.append("identity")
        return "actor", "workspace"

    class Context:
        workspace_id = "workspace"

    def fake_context(db, *, user_id, workspace_id):
        calls.append("context")
        assert user_id == "actor"
        assert workspace_id == "workspace"
        return Context()

    def fake_validate(db, context, *, path_params, query_profile_id):
        calls.append("ownership")
        assert path_params == {"profile_id": "sample"}
        assert query_profile_id is None

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    monkeypatch.setattr(main, "configured_fake_identity", fake_identity)
    monkeypatch.setattr(main, "resolve_context", fake_context)
    monkeypatch.setattr(main.workspace_scope, "validate_request_ownership", fake_validate)
    monkeypatch.setattr(main, "SessionLocal", FakeSession)

    app = FastAPI()
    router = APIRouter(route_class=main.TenantScopedRoute)

    @router.get("/api/profiles/{profile_id}/architecture-probe")
    def probe(profile_id: str):
        return {"profile_id": profile_id}

    app.include_router(router)
    with TestClient(app) as client:
        response = client.get("/api/profiles/sample/architecture-probe")
    assert response.status_code == 200
    assert response.json() == {"profile_id": "sample"}
    assert calls == ["identity", "context", "ownership"]


def test_public_health_is_explicitly_exempt_from_guard():
    routes = [
        route for route in main.app.routes
        if isinstance(route, APIRoute) and route.path == "/api/health"
    ]
    assert len(routes) == 1
    assert routes[0].methods == {"GET"}
    assert "/api/health" in main.TENANT_GUARD_PUBLIC_PATHS
