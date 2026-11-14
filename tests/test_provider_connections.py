from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import (
    AuditEvent, OAuthSession, Profile, ProviderConnection, User, Workspace,
    WorkspaceMember, WorkspaceRole,
)
from app.services import provider_connections
from app.services.tenancy import (
    DEFAULT_WORKSPACE_ID, TenantAccessDenied, ensure_default_tenant, resolve_context,
)


def _tenant_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    context_a = ensure_default_tenant(db)
    db.add(Profile(id="profile_a", workspace_id=DEFAULT_WORKSPACE_ID, name="Profile A"))
    db.add(User(id="user_b", email="b@example.invalid", display_name="B"))
    db.add(Workspace(id="workspace_b", name="Workspace B", slug="workspace-b", kind="customer"))
    db.flush()
    db.add(WorkspaceMember(
        workspace_id="workspace_b", user_id="user_b", role=WorkspaceRole.OWNER.value,
    ))
    db.add(Profile(id="profile_b", workspace_id="workspace_b", name="Profile B"))
    db.commit()
    context_b = resolve_context(db, user_id="user_b", workspace_id="workspace_b")
    return engine, db, context_a, context_b


def _complete(db, context, profile_id="profile_a", capabilities=None):
    connection, oauth_session, raw_state, authorization_url = provider_connections.start_connect(
        db, context, profile_id=profile_id, provider="fake",
        capabilities=capabilities or ["analytics", "publish"],
    )
    assert raw_state not in oauth_session.state_digest
    assert raw_state in authorization_url
    connected = provider_connections.complete_callback(
        db, context, provider="fake", raw_state=raw_state, code="fake-success",
    )
    return connected, raw_state


def test_full_fake_oauth_round_trip_and_persistence():
    engine, db, context, _ = _tenant_session()
    with db:
        connected, _ = _complete(db, context)
        connection_id = connected.id
        assert connected.status == "connected"
        assert connected.external_account_id == "fake-account-profile_a"
        assert provider_connections.serialize(connected)["capabilities"] == ["analytics", "publish"]
        assert connected.token_reference.startswith("fake-vault://")
    with Session(engine) as persisted:
        row = persisted.get(ProviderConnection, connection_id)
        assert row.status == "connected"
        assert row.connected_at is not None
        assert row.token_expires_at is not None


def test_disconnect_and_reconnect_use_same_connection():
    _, db, context, _ = _tenant_session()
    with db:
        connected, _ = _complete(db, context)
        connection_id = connected.id
        disconnected = provider_connections.disconnect(db, context, connection_id)
        assert disconnected.status == "disconnected"
        assert disconnected.token_reference == ""
        assert disconnected.disconnected_at is not None
        reconnecting, _, state, _ = provider_connections.reconnect(
            db, context, connection_id, capabilities=["analytics", "ads_read"],
        )
        assert reconnecting.id == connection_id
        assert reconnecting.status == "connecting"
        completed = provider_connections.complete_callback(
            db, context, provider="fake", raw_state=state, code="fake-success",
        )
        assert completed.status == "connected"
        assert provider_connections.serialize(completed)["capabilities"] == ["ads_read", "analytics"]


def test_reconnect_preserves_connection_type_and_workspace_unique_identity():
    _, db, context, _ = _tenant_session()
    with db:
        connection, _, state, _ = provider_connections.start_connect(
            db, context, profile_id=None, provider="fake",
            connection_type="ads", capabilities=["ads_read"],
        )
        connected = provider_connections.complete_callback(
            db, context, provider="fake", raw_state=state, code="fake-success",
        )
        assert connected.connection_type == "ads"
        connection_id = connected.id

        provider_connections.disconnect(db, context, connection_id)
        reconnecting, _, reconnect_state, _ = provider_connections.reconnect(
            db, context, connection_id, capabilities=["ads_read"],
        )
        assert reconnecting.id == connection_id
        assert reconnecting.connection_type == "ads"
        provider_connections.complete_callback(
            db, context, provider="fake", raw_state=reconnect_state, code="fake-success",
        )
        assert db.query(ProviderConnection).filter(
            ProviderConnection.workspace_id == context.workspace_id,
            ProviderConnection.profile_id.is_(None),
            ProviderConnection.provider == "fake",
            ProviderConnection.connection_type == "ads",
        ).count() == 1

        duplicate = ProviderConnection(
            workspace_id=context.workspace_id, profile_id=None, provider="fake",
            connection_type="ads", external_account_id=connected.external_account_id,
            status="disconnected",
        )
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_invalid_expired_and_replayed_state_are_rejected():
    _, db, context, _ = _tenant_session()
    with db:
        with pytest.raises(provider_connections.OAuthStateInvalid):
            provider_connections.complete_callback(
                db, context, provider="fake", raw_state="invalid", code="fake-success",
            )

        _, session, expired_state, _ = provider_connections.start_connect(
            db, context, profile_id="profile_a", provider="fake", capabilities=["analytics"],
        )
        session.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
        with pytest.raises(provider_connections.OAuthStateExpired):
            provider_connections.complete_callback(
                db, context, provider="fake", raw_state=expired_state, code="fake-success",
            )

        connected, used_state = _complete(db, context)
        assert connected.status == "connected"
        with pytest.raises(provider_connections.OAuthStateReplayed):
            provider_connections.complete_callback(
                db, context, provider="fake", raw_state=used_state, code="fake-success",
            )


def test_simulated_error_and_reauth_required_states():
    _, db, context, _ = _tenant_session()
    with db:
        _, _, error_state, _ = provider_connections.start_connect(
            db, context, profile_id="profile_a", provider="fake", capabilities=["analytics"],
        )
        errored = provider_connections.complete_callback(
            db, context, provider="fake", raw_state=error_state, code="fake-error",
        )
        assert errored.status == "error"
        assert errored.health == "error"
        assert errored.last_error

        _, _, reauth_state, _ = provider_connections.reconnect(db, context, errored.id)
        reauth = provider_connections.complete_callback(
            db, context, provider="fake", raw_state=reauth_state,
            code="fake-reauth-required",
        )
        assert reauth.status == "reauth_required"
        assert reauth.health == "reauth_required"


def test_workspace_a_cannot_read_disconnect_or_reconnect_workspace_b_connection():
    _, db, context_a, context_b = _tenant_session()
    with db:
        foreign, _ = _complete(db, context_b, profile_id="profile_b")
        assert provider_connections.list_connections(db, context_a) == []
        assert provider_connections.get_connection(db, context_a, foreign.id) is None
        with pytest.raises(TenantAccessDenied):
            provider_connections.disconnect(db, context_a, foreign.id)
        with pytest.raises(TenantAccessDenied):
            provider_connections.reconnect(db, context_a, foreign.id)
        assert db.get(ProviderConnection, foreign.id).status == "connected"


def test_callback_cannot_replace_saved_workspace_or_profile():
    _, db, context, _ = _tenant_session()
    with db:
        _, session, state, _ = provider_connections.start_connect(
            db, context, profile_id="profile_a", provider="fake", capabilities=["analytics"],
        )
        with pytest.raises(provider_connections.OAuthStateInvalid):
            provider_connections.complete_callback(
                db, context, provider="fake", raw_state=state, code="fake-success",
                claimed_workspace_id="workspace_b", claimed_profile_id="profile_b",
            )
        db.refresh(session)
        assert session.status == "pending"
        completed = provider_connections.complete_callback(
            db, context, provider="fake", raw_state=state, code="fake-success",
        )
        assert completed.workspace_id == DEFAULT_WORKSPACE_ID
        assert completed.profile_id == "profile_a"


def _cleanup_api_connection():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        rows = list(db.scalars(select(ProviderConnection).where(
            ProviderConnection.profile_id == "michal",
            ProviderConnection.provider == "fake",
        )).all())
        ids = [str(row.id) for row in rows]
        for row in rows:
            db.delete(row)
        if ids:
            db.query(AuditEvent).filter(
                AuditEvent.entity_type == "provider_connection",
                AuditEvent.entity_id.in_(ids),
            ).delete(synchronize_session=False)
        db.commit()


def test_api_round_trip_never_returns_token_or_secret_material():
    _cleanup_api_connection()
    try:
        with TestClient(app) as client:
            started = client.post("/api/provider-connections/connect", json={
                "profile_id": "michal",
                "provider": "fake",
                "capabilities": ["analytics", "publish", "ads_read"],
            })
            assert started.status_code == 200, started.text
            body = started.json()
            raw_state = parse_qs(urlparse(body["authorization_url"]).query)["state"][0]
            tampered = client.get("/api/provider-oauth/fake/callback", params={
                "state": raw_state,
                "code": "fake-success",
                "workspace_id": "workspace_b",
            })
            assert tampered.status_code in {400, 404}
            authorized = client.get(body["authorization_url"], follow_redirects=False)
            assert authorized.status_code == 303
            callback = client.get(authorized.headers["location"])
            assert callback.status_code == 200, callback.text
            detail = client.get(f"/api/provider-connections/{callback.json()['id']}")
            assert detail.status_code == 200
            serialized = str({"start": body, "callback": callback.json(), "detail": detail.json()}).lower()
            for forbidden in ("token_reference", "fake-vault", "app_secret", "access_token", "client_secret"):
                assert forbidden not in serialized
            assert detail.json()["status"] == "connected"
            assert detail.json()["capabilities"] == ["ads_read", "analytics", "publish"]
    finally:
        _cleanup_api_connection()
