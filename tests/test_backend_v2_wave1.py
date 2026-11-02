from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database import Base
from app.main import app
from app.models import AdPerformanceSnapshot, BusinessEvent, Campaign, ContentSession, EditorialSlot, PerformanceSnapshot, PipelineJob, Post, Profile, ProfilePolicy, ProviderConnection, User, Workspace, WorkspaceMember, WorkspaceRole
from app.services import campaigns, command_center, db_migrations, provider_connections
from app.services.tenancy import DEFAULT_WORKSPACE_ID, ensure_default_tenant, resolve_context


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def _second_workspace(db):
    db.add_all([
        User(id="wave_user_b", email="wave-b@example.invalid"),
        Workspace(id="wave_workspace_b", name="B", slug="wave-b"),
    ])
    db.flush()
    db.add(WorkspaceMember(workspace_id="wave_workspace_b", user_id="wave_user_b", role=WorkspaceRole.OWNER.value))
    db.commit()
    return resolve_context(db, user_id="wave_user_b", workspace_id="wave_workspace_b")


def test_wave1_migration_adds_nullable_campaign_links_without_rewriting_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"))
        for version in range(1, 5):
            conn.execute(text("INSERT INTO schema_migrations VALUES (:v, 'old', 'now')"), {"v": version})
    result = db_migrations.apply(engine)
    assert result["applied"] == [5, 6]
    with engine.connect() as conn:
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(posts)"))}
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(content_sessions)"))}
        assert "metadata_json" in {row[1] for row in conn.execute(text("PRAGMA table_info(provider_connections)"))}


def test_v5_to_v6_preserves_provider_and_oauth_rows_with_foreign_keys():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    saved = list(db_migrations.MIGRATIONS)
    try:
        db_migrations.MIGRATIONS[:] = saved[:5]
        db_migrations.apply(engine)
    finally:
        db_migrations.MIGRATIONS[:] = saved
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        conn.exec_driver_sql("INSERT INTO users VALUES ('migration_user','m@x','M',1,CURRENT_TIMESTAMP)")
        conn.exec_driver_sql("INSERT INTO workspaces VALUES ('migration_workspace','M','migration-w','customer',1,CURRENT_TIMESTAMP)")
        conn.exec_driver_sql("INSERT INTO profiles(id,workspace_id,name,profile_type,description,tone_prompt,media_folder,active,created_at) VALUES ('migration_profile','migration_workspace','M','brand','','','',1,CURRENT_TIMESTAMP)")
        conn.exec_driver_sql("INSERT INTO provider_connections(workspace_id,profile_id,provider,status,external_account_id,external_account_label,capabilities_json,token_reference,token_type,refresh_supported,last_error,health,created_at,updated_at,connection_type,granted_scopes_json,expires_at,last_verified_at,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,?)", ('migration_workspace','migration_profile','fake','connected','account','Label','[\"analytics\"]','opaque-ref','ref',1,'','healthy','instagram','[\"scope\"]','{\"nested\":{\"value\":1}}'))
        conn.exec_driver_sql("INSERT INTO oauth_sessions(id,state_digest,actor_user_id,workspace_id,profile_id,connection_id,provider,requested_capabilities_json,status,expires_at,last_error,created_at) VALUES (?,?,?,?,?,?,?,?,'pending',CURRENT_TIMESTAMP,'',CURRENT_TIMESTAMP)", ('migration_session','digest','migration_user','migration_workspace','migration_profile',1,'fake','[\"analytics\"]'))
    assert db_migrations.apply(engine)["applied"] == [6]
    with engine.connect() as conn:
        assert tuple(conn.exec_driver_sql("SELECT connection_type,granted_scopes_json,metadata_json FROM provider_connections").one()) == ('instagram','["scope"]','{"nested":{"value":1}}')
        assert not conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        assert len(conn.exec_driver_sql("PRAGMA foreign_key_list(provider_connections)").fetchall()) == 2
        assert len(conn.exec_driver_sql("PRAGMA foreign_key_list(oauth_sessions)").fetchall()) == 4
    assert db_migrations.apply(engine)["applied"] == []


def test_campaign_crud_summary_and_workspace_isolation():
    db = _db()
    try:
        ctx_a = ensure_default_tenant(db)
        db.add(Profile(id="wave_profile_a", workspace_id=DEFAULT_WORKSPACE_ID, name="A"))
        db.commit()
        campaign = campaigns.create_campaign(db, ctx_a, profile_id="wave_profile_a", name="Launch", status="PLANNED", target_platforms=["instagram"])
        session = ContentSession(profile_id="wave_profile_a", campaign_id=campaign.id, status="PLANNED")
        post = Post(profile_id="wave_profile_a", campaign_id=campaign.id, title="Campaign post", status="SCHEDULED")
        db.add_all([session, post]); db.flush()
        db.add(EditorialSlot(session_id=session.id, profile_id="wave_profile_a", campaign_id=campaign.id, slot_key="wave-1", status="WAITING_FOR_HUMAN", scheduled_for=datetime.utcnow() + timedelta(days=1)))
        db.commit()
        summary = campaigns.summary(db, ctx_a, campaign.id)
        assert summary["counts"] == {"posts": 1, "editorial_slots": 1, "content_sessions": 1, "waiting_for_review": 1, "scheduled_posts": 1, "ads_recommendations": 0}
        ctx_b = _second_workspace(db)
        assert campaigns.get_campaign(db, ctx_b, campaign.id) is None
        try:
            campaigns.update_campaign(db, ctx_b, campaign.id, name="stolen")
        except Exception as exc:
            assert "outside" in str(exc)
        else:
            raise AssertionError("cross-workspace mutation succeeded")
        assert campaigns.update_campaign(db, ctx_a, campaign.id, status="ACTIVE").status == "ACTIVE"
        db.add(Profile(id="wave_profile_other", workspace_id=DEFAULT_WORKSPACE_ID, name="Other")); db.commit()
        try:
            campaigns.update_campaign(db, ctx_a, campaign.id, profile_id="wave_profile_other")
        except ValueError as exc:
            assert "immutable" in str(exc)
        else:
            raise AssertionError("service allowed campaign profile mutation")
    finally:
        db.close()


def test_command_center_uses_real_state_and_explicit_blockers():
    db = _db()
    try:
        ctx = ensure_default_tenant(db)
        empty = command_center.build(db, ctx)
        assert empty["readiness"]["ready"] is False
        assert empty["analytics"]["available"] is False
        db.add(Profile(id="wave_cc", workspace_id=DEFAULT_WORKSPACE_ID, name="Command Center")); db.commit()
        db.add(ProfilePolicy(profile_id="wave_cc", autonomy_enabled=True, publishing_enabled=True, analytics_enabled=True))
        campaign = campaigns.create_campaign(db, ctx, profile_id="wave_cc", name="Active", status="ACTIVE")
        db.add_all([
            Post(profile_id="wave_cc", campaign_id=campaign.id, status="SCHEDULED"),
            ProviderConnection(workspace_id=DEFAULT_WORKSPACE_ID, profile_id="wave_cc", provider="mock", status="connected", health="healthy"),
            PerformanceSnapshot(profile_id="wave_cc", platform="instagram", external_content_id="organic-1"),
            BusinessEvent(profile_id="wave_cc", event_type="REVENUE", amount=10),
            AdPerformanceSnapshot(profile_id="wave_cc", platform="meta", impressions=100),
        ])
        db.commit()
        result = command_center.build(db, ctx)
        assert result["campaigns"]["active_count"] == 1
        assert result["calendar"]["scheduled_posts"] == 1
        assert result["provider_connections"][0]["provider"] == "mock"
        assert result["profile_states"] == [{"profile_id": "wave_cc", "autonomy_enabled": True, "publishing_enabled": True, "analytics_enabled": True}]
        assert result["analytics"]["available"] is True
        assert result["analytics"]["organic_performance"]["records"] == 1
        assert result["analytics"]["business_revenue"]["records"] == 1
        assert result["analytics"]["paid_performance"]["records"] == 1
    finally:
        db.close()


def test_campaign_api_smoke_and_legacy_profiles_remain_available():
    with TestClient(app) as client:
        profiles = client.get("/api/profiles")
        assert profiles.status_code == 200
        profile_id = profiles.json()[0]["id"]
        workspace_id = profiles.json()[0]["workspace_id"]
        created = client.post(f"/api/workspaces/{workspace_id}/campaigns", json={"profile_id": profile_id, "name": "API wave"})
        assert created.status_code == 201, created.text
        campaign_id = created.json()["id"]
        assert client.get(f"/api/campaigns/{campaign_id}/summary").status_code == 200
        assert client.post(f"/api/campaigns/{campaign_id}/archive").json()["status"] == "ARCHIVED"
        assert client.get(f"/api/workspaces/{workspace_id}/command-center").status_code == 200


def test_campaign_api_cannot_move_campaign_to_another_profile():
    with TestClient(app) as client:
        profiles = client.get("/api/profiles").json()
        workspace_id = profiles[0]["workspace_id"]
        first, second = profiles[0]["id"], profiles[1]["id"]
        created = client.post(f"/api/workspaces/{workspace_id}/campaigns", json={"profile_id": first, "name": "Immutable profile"})
        assert created.status_code == 201
        changed = client.patch(f"/api/campaigns/{created.json()['id']}", json={"profile_id": second, "name": "Renamed"})
        assert changed.status_code == 422
        assert client.get(f"/api/campaigns/{created.json()['id']}").json()["profile_id"] == first


def test_workspace_and_profile_provider_connections_enforce_correct_ownership_and_metadata():
    db = _db()
    try:
        ctx_a = ensure_default_tenant(db)
        ctx_b = _second_workspace(db)
        db.add_all([
            Profile(id="wave_provider_a", workspace_id=DEFAULT_WORKSPACE_ID, name="A"),
            Profile(id="wave_provider_b", workspace_id="wave_workspace_b", name="B"),
        ])
        db.commit()
        workspace_connection = ProviderConnection(
            workspace_id=DEFAULT_WORKSPACE_ID, profile_id=None, provider="fake", status="connected",
            capabilities_json='["analytics"]', granted_scopes_json='["analytics"]',
            expires_at=datetime.utcnow() + timedelta(days=7), last_verified_at=datetime.utcnow(),
            metadata_json='{"label":"workspace connection","token_hint":"must not leak"}',
        )
        profile_connection = ProviderConnection(workspace_id=DEFAULT_WORKSPACE_ID, profile_id="wave_provider_a", provider="fake", status="connected")
        db.add_all([workspace_connection, profile_connection]); db.commit()
        assert provider_connections.require_connection(db, ctx_a, workspace_connection.id).profile_id is None
        assert provider_connections.require_connection(db, ctx_a, profile_connection.id).profile_id == "wave_provider_a"
        assert provider_connections.get_connection(db, ctx_b, workspace_connection.id) is None
        visible = provider_connections.serialize(workspace_connection)
        assert visible["granted_scopes"] == ["analytics"]
        assert visible["expires_at"] is not None and visible["last_verified_at"] is not None
        assert visible["metadata"] == {"label": "workspace connection"}
        provider_connections.disconnect(db, ctx_a, workspace_connection.id)
        assert workspace_connection.status == "disconnected"
    finally:
        db.close()


def test_fake_provider_callback_persists_browser_safe_metadata_lifecycle():
    db = _db()
    try:
        ctx = ensure_default_tenant(db)
        db.add(Profile(id="wave_provider_metadata", workspace_id=DEFAULT_WORKSPACE_ID, name="Metadata")); db.commit()
        _, _, state, _ = provider_connections.start_connect(
            db, ctx, profile_id="wave_provider_metadata", provider="fake", capabilities=["analytics", "publish"],
        )
        connection = provider_connections.complete_callback(db, ctx, provider="fake", raw_state=state, code="fake-success")
        body = provider_connections.serialize(connection)
        assert body["granted_scopes"] == ["fake:analytics", "fake:publish"]
        assert body["expires_at"] is not None and body["last_verified_at"] is not None
        assert body["metadata"]["provider"] == "fake"
        assert "token_reference" not in body and "token" not in str(body["metadata"])
    finally:
        db.close()
