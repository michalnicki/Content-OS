"""C3 API coverage: customer-facing setup remains within the C1/C2 tenant boundary."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import AuditEvent, OAuthSession, Profile, ProfilePolicy, ProviderConnection, Workspace, WorkspaceMember


def _clean_workspace(workspace_id: str) -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        profile_ids = list(db.scalars(select(Profile.id).where(Profile.workspace_id == workspace_id)))
        if profile_ids:
            db.query(OAuthSession).filter(OAuthSession.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(ProviderConnection).filter(ProviderConnection.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(ProfilePolicy).filter(ProfilePolicy.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(Profile).filter(Profile.id.in_(profile_ids)).delete(synchronize_session=False)
        db.query(AuditEvent).filter(AuditEvent.workspace_id == workspace_id).delete(synchronize_session=False)
        db.query(WorkspaceMember).filter(WorkspaceMember.workspace_id == workspace_id).delete(synchronize_session=False)
        db.query(Workspace).filter(Workspace.id == workspace_id).delete(synchronize_session=False)
        db.commit()


def _authorize(client: TestClient, headers: dict[str, str], authorization_url: str, outcome: str = "success") -> dict:
    separator = "&" if "?" in authorization_url else "?"
    redirect = client.get(f"{authorization_url}{separator}outcome={outcome}", headers=headers, follow_redirects=False)
    assert redirect.status_code == 303, redirect.text
    callback = client.get(redirect.headers["location"], headers=headers)
    assert callback.status_code == 200, callback.text
    return callback.json()


def test_first_onboarding_creates_tenant_profile_and_separate_account_connections():
    workspace_id = ""
    try:
        with TestClient(app) as client:
            workspaces = client.get("/api/onboarding/workspaces")
            assert workspaces.status_code == 200

            created_workspace = client.post("/api/onboarding/workspaces", json={"name": "C3 Onboarding Test"})
            assert created_workspace.status_code == 201, created_workspace.text
            workspace = created_workspace.json()
            workspace_id = workspace["id"]
            headers = {"X-Workspace-ID": workspace_id}

            # A new workspace is a first-run state rather than a copy of another tenant's profiles.
            assert client.get("/api/profiles", headers=headers).json() == []
            profile_response = client.post("/api/onboarding/profiles", headers=headers, json={
                "name": "North Studio", "profile_type": "agency-client",
            })
            assert profile_response.status_code == 201, profile_response.text
            profile = profile_response.json()
            assert profile["workspace_id"] == workspace_id
            assert profile["profile_type"] == "agency-client"

            grants = {
                "instagram": ["analytics", "publish"],
                "facebook": ["analytics"],
                "ads": ["ads_read", "ads_write"],
            }
            connections = {}
            for provider, capabilities in grants.items():
                started = client.post("/api/provider-connections/connect", headers=headers, json={
                    "profile_id": profile["id"], "provider": provider, "capabilities": capabilities,
                })
                assert started.status_code == 200, started.text
                connections[provider] = _authorize(client, headers, started.json()["authorization_url"])
                assert connections[provider]["provider"] == provider
                assert connections[provider]["status"] == "connected"
                assert connections[provider]["capabilities"] == capabilities

            listed = client.get(f"/api/provider-connections?profile_id={profile['id']}", headers=headers)
            assert listed.status_code == 200
            assert {row["provider"] for row in listed.json()} == {"instagram", "facebook", "ads"}

            # Recovery stays customer-facing while explicitly carrying the requested grants.
            facebook = connections["facebook"]
            errored_start = client.post(
                f"/api/provider-connections/{facebook['id']}/reconnect", headers=headers,
                json={"capabilities": ["analytics", "publish"]},
            )
            errored = _authorize(client, headers, errored_start.json()["authorization_url"], outcome="error")
            assert errored["status"] == "error"

            reauth_start = client.post(
                f"/api/provider-connections/{facebook['id']}/reconnect", headers=headers,
                json={"capabilities": ["analytics", "publish"]},
            )
            reauth = _authorize(client, headers, reauth_start.json()["authorization_url"], outcome="reauth_required")
            assert reauth["status"] == "reauth_required"

            recovered_start = client.post(
                f"/api/provider-connections/{facebook['id']}/reconnect", headers=headers,
                json={"capabilities": ["analytics", "publish"]},
            )
            recovered = _authorize(client, headers, recovered_start.json()["authorization_url"])
            assert recovered["status"] == "connected"
            assert recovered["capabilities"] == ["analytics", "publish"]

            # The default workspace cannot read the new tenant's profile or connections.
            assert client.get(f"/api/provider-connections?profile_id={profile['id']}").status_code == 404
            assert client.get(f"/api/provider-connections/{connections['instagram']['id']}").status_code == 404

            # The rendered product shell and API contracts contain no credential UI/material.
            page = client.get("/")
            assert page.status_code == 200
            for forbidden in ("App ID", "App Secret", "client_secret", "access_token", "token_reference"):
                assert forbidden not in page.text
            serialized = str([connections, listed.json()]).lower()
            for forbidden in ("fake-vault", "token_reference", "access_token", "client_secret"):
                assert forbidden not in serialized
    finally:
        if workspace_id:
            _clean_workspace(workspace_id)
