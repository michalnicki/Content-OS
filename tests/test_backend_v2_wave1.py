from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database import Base
from app.main import app
from app.models import Campaign, ContentSession, EditorialSlot, PipelineJob, Post, Profile, ProviderConnection, User, Workspace, WorkspaceMember, WorkspaceRole
from app.services import campaigns, command_center, db_migrations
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
    assert result["applied"] == [5]
    with engine.connect() as conn:
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(posts)"))}
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(content_sessions)"))}
        assert "metadata_json" in {row[1] for row in conn.execute(text("PRAGMA table_info(provider_connections)"))}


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
        campaign = campaigns.create_campaign(db, ctx, profile_id="wave_cc", name="Active", status="ACTIVE")
        db.add_all([
            Post(profile_id="wave_cc", campaign_id=campaign.id, status="SCHEDULED"),
            ProviderConnection(workspace_id=DEFAULT_WORKSPACE_ID, profile_id="wave_cc", provider="mock", status="connected", health="healthy"),
        ])
        db.commit()
        result = command_center.build(db, ctx)
        assert result["campaigns"]["active_count"] == 1
        assert result["calendar"]["scheduled_posts"] == 1
        assert result["provider_connections"][0]["provider"] == "mock"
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
