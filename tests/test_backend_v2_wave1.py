from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal
from app.main import app
from app.models import AdPerformanceSnapshot, BusinessEvent, Campaign, ContentSession, EditorialSlot, PerformanceSnapshot, PipelineJob, Post, Profile, ProfilePolicy, ProviderConnection, ReviewOption, User, Workspace, WorkspaceMember, WorkspaceRole
from app.services import campaigns, command_center, db_migrations, job_queue, provider_connections, review_service, session_planner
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


def _materialize_planned_post(db, profile_id, slot_key, campaign_id=None):
    session = job_queue.create_session(db, profile_id, goal="Campaign context", campaign_id=campaign_id)
    [slot] = session_planner.persist_plan(db, session, {"slots": [{
        "slot_key": slot_key,
        "scheduled_for": (datetime.utcnow() + timedelta(days=1)).isoformat(),
        "theme": "Launch",
        "lane": "proven",
        "format": "photo",
        "platform": "instagram",
        "objective": "engagement",
        "content_tier": "STANDARD",
        "rationale": "Campaign context regression",
        "media_query": "launch",
        "creative_brief": {},
        "research_refs": [],
        "strategy_score": 1.0,
    }]})
    slot.status = "WAITING_FOR_HUMAN"
    db.add(slot)
    db.flush()
    option = ReviewOption(
        slot_id=slot.id, profile_id=profile_id, option_no=1,
        status="READY", asset_ids_json="[]", caption="Launch copy",
    )
    db.add(option)
    db.commit()
    result = review_service.approve_option(db, option.id)
    return session, slot, db.get(Post, result["post_id"])


def test_wave1_migration_adds_nullable_campaign_links_without_rewriting_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"))
        for version in range(1, 5):
            conn.execute(text("INSERT INTO schema_migrations VALUES (:v, 'old', 'now')"), {"v": version})
    result = db_migrations.apply(engine)
    assert result["applied"] == [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    with engine.connect() as conn:
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(posts)"))}
        assert "campaign_id" in {row[1] for row in conn.execute(text("PRAGMA table_info(content_sessions)"))}
        assert "metadata_json" in {row[1] for row in conn.execute(text("PRAGMA table_info(provider_connections)"))}


def test_v5_to_v6_preserves_provider_and_oauth_rows_with_foreign_keys():
    """Exercise v6 against a fixed historical post-v5 schema, not current ORM metadata."""
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    with engine.begin() as conn:
        conn.exec_driver_sql("""
            CREATE TABLE users (
                id VARCHAR(64) PRIMARY KEY, email VARCHAR(320) NOT NULL UNIQUE,
                display_name VARCHAR(120) DEFAULT '', active BOOLEAN DEFAULT 1, created_at DATETIME
            )
        """)
        conn.exec_driver_sql("""
            CREATE TABLE workspaces (
                id VARCHAR(64) PRIMARY KEY, name VARCHAR(120) NOT NULL,
                slug VARCHAR(120) NOT NULL UNIQUE, kind VARCHAR(32) DEFAULT 'customer',
                active BOOLEAN DEFAULT 1, created_at DATETIME
            )
        """)
        conn.exec_driver_sql("""
            CREATE TABLE profiles (
                id VARCHAR(64) PRIMARY KEY, workspace_id VARCHAR(64) NOT NULL,
                name VARCHAR(120) NOT NULL, profile_type VARCHAR(64) DEFAULT 'brand',
                description TEXT DEFAULT '', tone_prompt TEXT DEFAULT '', media_folder VARCHAR(500) DEFAULT '',
                active BOOLEAN DEFAULT 1, created_at DATETIME,
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE RESTRICT
            )
        """)
        conn.exec_driver_sql("""
            CREATE TABLE provider_connections (
                id INTEGER PRIMARY KEY, workspace_id VARCHAR(64) NOT NULL,
                profile_id VARCHAR(64) NOT NULL, provider VARCHAR(64) NOT NULL,
                status VARCHAR(32) NOT NULL, external_account_id VARCHAR(250) DEFAULT '',
                external_account_label VARCHAR(250) DEFAULT '', capabilities_json TEXT DEFAULT '[]',
                token_reference VARCHAR(500) DEFAULT '', token_type VARCHAR(64) DEFAULT '',
                token_issued_at DATETIME, token_expires_at DATETIME, refresh_supported BOOLEAN DEFAULT 0,
                connected_at DATETIME, disconnected_at DATETIME, last_error TEXT DEFAULT '',
                health VARCHAR(32) DEFAULT 'unknown', health_checked_at DATETIME,
                created_at DATETIME, updated_at DATETIME,
                connection_type VARCHAR(64) DEFAULT 'social', granted_scopes_json TEXT DEFAULT '[]',
                expires_at DATETIME, last_verified_at DATETIME, metadata_json TEXT DEFAULT '{}',
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
                FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
                UNIQUE(profile_id, provider)
            )
        """)
        for sql in (
            "CREATE INDEX ix_provider_connections_workspace_id ON provider_connections(workspace_id)",
            "CREATE INDEX ix_provider_connections_profile_id ON provider_connections(profile_id)",
            "CREATE INDEX ix_provider_connections_provider ON provider_connections(provider)",
            "CREATE INDEX ix_provider_connections_status ON provider_connections(status)",
            "CREATE INDEX ix_provider_connections_workspace_profile ON provider_connections(workspace_id, profile_id)",
        ):
            conn.exec_driver_sql(sql)
        conn.exec_driver_sql("""
            CREATE TABLE oauth_sessions (
                id VARCHAR(64) PRIMARY KEY, state_digest VARCHAR(64) NOT NULL,
                actor_user_id VARCHAR(64) NOT NULL, workspace_id VARCHAR(64) NOT NULL,
                profile_id VARCHAR(64) NOT NULL, connection_id INTEGER NOT NULL,
                provider VARCHAR(64) NOT NULL, requested_capabilities_json TEXT DEFAULT '[]',
                status VARCHAR(32) NOT NULL, expires_at DATETIME NOT NULL, used_at DATETIME,
                last_error TEXT DEFAULT '', created_at DATETIME,
                FOREIGN KEY(actor_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
                FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY(connection_id) REFERENCES provider_connections(id) ON DELETE CASCADE
            )
        """)
        for sql in (
            "CREATE UNIQUE INDEX ix_oauth_sessions_state_digest ON oauth_sessions(state_digest)",
            "CREATE INDEX ix_oauth_sessions_actor_user_id ON oauth_sessions(actor_user_id)",
            "CREATE INDEX ix_oauth_sessions_workspace_id ON oauth_sessions(workspace_id)",
            "CREATE INDEX ix_oauth_sessions_profile_id ON oauth_sessions(profile_id)",
            "CREATE INDEX ix_oauth_sessions_connection_id ON oauth_sessions(connection_id)",
            "CREATE INDEX ix_oauth_sessions_status ON oauth_sessions(status)",
            "CREATE INDEX ix_oauth_sessions_expires_at ON oauth_sessions(expires_at)",
            "CREATE INDEX ix_oauth_sessions_tenant_state ON oauth_sessions(workspace_id, actor_user_id, state_digest)",
        ):
            conn.exec_driver_sql(sql)
        conn.exec_driver_sql("""
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL
            )
        """)
        for version in range(1, 6):
            conn.exec_driver_sql(
                "INSERT INTO schema_migrations(version,name,applied_at) VALUES (?,?,?)",
                (version, f"v{version}", "2026-11-01T00:00:00+00:00"),
            )
        conn.exec_driver_sql(
            "INSERT INTO users VALUES (?,?,?,?,?)",
            ("migration_user", "m@x", "M", 1, "2026-11-01 00:00:00"),
        )
        conn.exec_driver_sql(
            "INSERT INTO workspaces VALUES (?,?,?,?,?,?)",
            ("migration_workspace", "M", "migration-w", "customer", 1, "2026-11-01 00:00:00"),
        )
        conn.exec_driver_sql(
            "INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?,?)",
            ("migration_profile", "migration_workspace", "M", "brand", "", "", "", 1, "2026-11-01 00:00:00"),
        )
        conn.exec_driver_sql("""
            INSERT INTO provider_connections(
                id,workspace_id,profile_id,provider,status,external_account_id,external_account_label,
                capabilities_json,token_reference,token_type,token_issued_at,token_expires_at,
                refresh_supported,connected_at,disconnected_at,last_error,health,health_checked_at,
                created_at,updated_at,connection_type,granted_scopes_json,expires_at,last_verified_at,metadata_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            41, "migration_workspace", "migration_profile", "fake", "connected", "account", "Label",
            '["analytics"]', "opaque-ref", "fake_reference", "2026-11-01 01:00:00",
            "2026-12-01 01:00:00", 1, "2026-11-01 01:01:00", None, "", "healthy",
            "2026-11-01 01:02:00", "2026-11-01 01:00:00", "2026-11-01 01:02:00",
            "instagram", '["scope"]', "2026-12-01 01:00:00", "2026-11-01 01:02:00",
            '{"nested":{"value":1}}',
        ))
        conn.exec_driver_sql("""
            INSERT INTO oauth_sessions(
                id,state_digest,actor_user_id,workspace_id,profile_id,connection_id,provider,
                requested_capabilities_json,status,expires_at,used_at,last_error,created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            "migration_session", "digest", "migration_user", "migration_workspace",
            "migration_profile", 41, "fake", '["analytics"]', "pending",
            "2026-11-01 01:10:00", None, "", "2026-11-01 01:00:30",
        ))
        provider_before = tuple(conn.exec_driver_sql(
            "SELECT id,workspace_id,profile_id,provider,connection_type,status,external_account_id,"
            "granted_scopes_json,metadata_json FROM provider_connections"
        ).one())
        oauth_before = tuple(conn.exec_driver_sql(
            "SELECT id,state_digest,actor_user_id,workspace_id,profile_id,connection_id,provider,"
            "requested_capabilities_json,status,expires_at,used_at,last_error,created_at FROM oauth_sessions"
        ).one())

    Base.metadata.create_all(engine)
    assert db_migrations.apply(engine)["applied"] == [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]

    with engine.connect() as conn:
        provider_after = tuple(conn.exec_driver_sql(
            "SELECT id,workspace_id,profile_id,provider,connection_type,status,external_account_id,"
            "granted_scopes_json,metadata_json FROM provider_connections"
        ).one())
        oauth_after = tuple(conn.exec_driver_sql(
            "SELECT id,state_digest,actor_user_id,workspace_id,profile_id,connection_id,provider,"
            "requested_capabilities_json,status,expires_at,used_at,last_error,created_at FROM oauth_sessions"
        ).one())
        assert provider_after == provider_before
        assert oauth_after == oauth_before
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM oauth_sessions").scalar_one() == 1
        assert not conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        assert len(conn.exec_driver_sql("PRAGMA foreign_key_list(provider_connections)").fetchall()) == 2
        assert len(conn.exec_driver_sql("PRAGMA foreign_key_list(oauth_sessions)").fetchall()) == 4

        oauth_indexes = {row[1] for row in conn.exec_driver_sql("PRAGMA index_list(oauth_sessions)")}
        assert {
            "ix_oauth_sessions_state_digest", "ix_oauth_sessions_actor_user_id",
            "ix_oauth_sessions_workspace_id", "ix_oauth_sessions_profile_id",
            "ix_oauth_sessions_connection_id", "ix_oauth_sessions_status",
            "ix_oauth_sessions_expires_at", "ix_oauth_sessions_tenant_state",
        } <= oauth_indexes
        provider_indexes = {row[1] for row in conn.exec_driver_sql("PRAGMA index_list(provider_connections)")}
        assert {
            "ix_provider_connections_workspace_profile", "ix_provider_connections_workspace_id",
            "ix_provider_connections_profile_id", "ix_provider_connections_provider",
            "ix_provider_connections_status", "uq_provider_connection_workspace_identity",
        } <= provider_indexes

        conn.exec_driver_sql("""
            INSERT INTO provider_connections(
                id,workspace_id,profile_id,provider,connection_type,status,external_account_id
            ) VALUES (42,'migration_workspace',NULL,'fake','workspace','disconnected','')
        """)
        with pytest.raises(IntegrityError):
            conn.exec_driver_sql("""
                INSERT INTO provider_connections(
                    id,workspace_id,profile_id,provider,connection_type,status,external_account_id
                ) VALUES (43,'migration_workspace',NULL,'fake','workspace','disconnected','')
            """)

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


def test_campaign_context_survives_pipeline_and_legacy_flow_stays_unlinked():
    db = _db()
    try:
        context = ensure_default_tenant(db)
        profile_id = "wave_campaign_pipeline"
        db.add(Profile(id=profile_id, workspace_id=DEFAULT_WORKSPACE_ID, name="Campaign pipeline"))
        db.commit()
        campaign = campaigns.create_campaign(
            db, context, profile_id=profile_id, name="Pipeline launch", status="ACTIVE",
        )

        linked_session, linked_slot, linked_post = _materialize_planned_post(
            db, profile_id, "linked-slot", campaign.id,
        )
        legacy_session, legacy_slot, legacy_post = _materialize_planned_post(
            db, profile_id, "legacy-slot",
        )

        assert (linked_session.campaign_id, linked_slot.campaign_id, linked_post.campaign_id) == (
            campaign.id, campaign.id, campaign.id,
        )
        assert (legacy_session.campaign_id, legacy_slot.campaign_id, legacy_post.campaign_id) == (
            None, None, None,
        )
        assert campaigns.summary(db, context, campaign.id)["counts"] == {
            "posts": 1,
            "editorial_slots": 1,
            "content_sessions": 1,
            "waiting_for_review": 0,
            "scheduled_posts": 1,
            "ads_recommendations": 0,
        }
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


def test_create_session_scopes_campaign_to_active_tenant_and_profile():
    foreign_workspace_id = "wave_session_campaign_foreign_workspace"
    foreign_profile_id = "wave_session_campaign_foreign_profile"
    try:
        with TestClient(app) as client:
            profiles = client.get("/api/profiles").json()
            workspace_id = profiles[0]["workspace_id"]
            first, second = profiles[0]["id"], profiles[1]["id"]
            created = client.post(
                f"/api/workspaces/{workspace_id}/campaigns",
                json={"profile_id": first, "name": "Session campaign scope"},
            )
            assert created.status_code == 201, created.text
            campaign_id = created.json()["id"]

            accepted = client.post(
                "/api/sessions",
                params={"profile_id": first, "campaign_id": campaign_id},
            )
            assert accepted.status_code == 200, accepted.text
            assert accepted.json()["campaign_id"] == campaign_id

            wrong_profile = client.post(
                "/api/sessions",
                params={"profile_id": second, "campaign_id": campaign_id},
            )
            assert wrong_profile.status_code == 404
            assert wrong_profile.json()["detail"] == "Campaign not found"

            with SessionLocal() as db:
                old_campaigns = db.query(Campaign).filter(Campaign.profile_id == foreign_profile_id).all()
                for old_campaign in old_campaigns:
                    db.delete(old_campaign)
                old_profile = db.get(Profile, foreign_profile_id)
                if old_profile:
                    db.delete(old_profile)
                old_workspace = db.get(Workspace, foreign_workspace_id)
                if old_workspace:
                    db.delete(old_workspace)
                db.commit()
                db.add(Workspace(
                    id=foreign_workspace_id, name="Foreign campaign workspace",
                    slug=foreign_workspace_id,
                ))
                db.flush()
                db.add(Profile(
                    id=foreign_profile_id, workspace_id=foreign_workspace_id,
                    name="Foreign campaign profile",
                ))
                db.flush()
                foreign_campaign = Campaign(
                    workspace_id=foreign_workspace_id, profile_id=foreign_profile_id,
                    name="Foreign campaign",
                )
                db.add(foreign_campaign)
                db.commit()
                foreign_campaign_id = foreign_campaign.id

            cross_workspace = client.post(
                "/api/sessions",
                params={"profile_id": first, "campaign_id": foreign_campaign_id},
            )
            assert cross_workspace.status_code == 404
            assert cross_workspace.json()["detail"] == "Campaign not found"
    finally:
        with SessionLocal() as db:
            for campaign in db.query(Campaign).filter(Campaign.profile_id == foreign_profile_id).all():
                db.delete(campaign)
            profile = db.get(Profile, foreign_profile_id)
            if profile:
                db.delete(profile)
            workspace = db.get(Workspace, foreign_workspace_id)
            if workspace:
                db.delete(workspace)
            db.commit()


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
