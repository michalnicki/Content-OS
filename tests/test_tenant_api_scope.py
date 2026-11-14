from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import (
    AdRecommendation,
    Asset,
    ContentSession,
    EditorialSlot,
    PipelineJob,
    Post,
    Profile,
    ProfilePolicy,
    ProviderConnection,
    OAuthSession,
    PublicationAttempt,
    ReviewOption,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)


PREFIX = "tenant_api_scope_"
USER_B = PREFIX + "user_b"
WORKSPACE_B = PREFIX + "workspace_b"
PROFILE_B = PREFIX + "profile_b"


def _cleanup(db):
    db.query(OAuthSession).filter(OAuthSession.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(ProviderConnection).filter(ProviderConnection.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(PublicationAttempt).filter(PublicationAttempt.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(AdRecommendation).filter(AdRecommendation.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(ReviewOption).filter(ReviewOption.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(PipelineJob).filter(PipelineJob.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(EditorialSlot).filter(EditorialSlot.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(ContentSession).filter(ContentSession.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(Asset).filter(Asset.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(Post).filter(Post.profile_id == PROFILE_B).delete(synchronize_session=False)
    db.query(ProfilePolicy).filter(ProfilePolicy.profile_id == PROFILE_B).delete(synchronize_session=False)
    profile = db.get(Profile, PROFILE_B)
    if profile:
        db.delete(profile)
    membership = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == WORKSPACE_B,
        WorkspaceMember.user_id == USER_B,
    ))
    if membership:
        db.delete(membership)
    workspace = db.get(Workspace, WORKSPACE_B)
    if workspace:
        db.delete(workspace)
    user = db.get(User, USER_B)
    if user:
        db.delete(user)
    db.commit()


def _seed_foreign_workspace():
    db = SessionLocal()
    _cleanup(db)

    db.add(User(
        id=USER_B,
        email=f"{USER_B}@example.invalid",
        display_name="Tenant B",
    ))
    db.add(Workspace(
        id=WORKSPACE_B,
        name="Tenant B",
        slug=WORKSPACE_B,
        kind="customer",
    ))
    db.flush()
    db.add(WorkspaceMember(
        workspace_id=WORKSPACE_B,
        user_id=USER_B,
        role=WorkspaceRole.OWNER.value,
    ))
    profile = Profile(
        id=PROFILE_B,
        workspace_id=WORKSPACE_B,
        name="Foreign tenant profile",
        profile_type="brand",
    )
    db.add(profile)
    db.flush()
    db.add(ProfilePolicy(
        profile_id=PROFILE_B,
        autonomy_enabled=False,
        analytics_enabled=True,
        publishing_enabled=True,
    ))
    connection = ProviderConnection(
        workspace_id=WORKSPACE_B,
        profile_id=PROFILE_B,
        provider="fake",
        status="connected",
        external_account_id="foreign-account",
        external_account_label="Foreign provider account",
        capabilities_json='["analytics"]',
        token_reference="fake-vault://foreign",
        health="healthy",
    )
    db.add(connection)

    asset = Asset(
        profile_id=PROFILE_B,
        source="local_folder",
        path="/tmp/tenant-b.jpg",
        filename="tenant-b.jpg",
        media_type="image",
        content_hash=PREFIX + "hash",
        status="AI_REVIEWED",
    )
    post = Post(
        profile_id=PROFILE_B,
        title="Foreign scheduled post",
        format="photo",
        status="SCHEDULED",
        publish_at=datetime.utcnow() - timedelta(minutes=5),
    )
    session = ContentSession(
        profile_id=PROFILE_B,
        kind="editorial_cycle",
        status="QUEUED",
        goal="Foreign tenant session",
    )
    db.add_all([asset, post, session])
    db.flush()

    slot = EditorialSlot(
        session_id=session.id,
        profile_id=PROFILE_B,
        slot_key=PREFIX + "slot",
        status="WAITING_FOR_HUMAN",
        scheduled_for=datetime.utcnow() + timedelta(days=1),
        theme="Foreign",
    )
    job = PipelineJob(
        session_id=session.id,
        profile_id=PROFILE_B,
        job_key=PREFIX + "job",
        job_type="RESEARCH",
        status="PENDING",
    )
    db.add_all([slot, job])
    db.flush()

    option = ReviewOption(
        slot_id=slot.id,
        profile_id=PROFILE_B,
        option_no=1,
        status="READY",
        asset_ids_json=f"[{asset.id}]",
        caption="Foreign",
    )
    recommendation = AdRecommendation(
        profile_id=PROFILE_B,
        platform="meta",
        post_id=post.id,
        recommendation_type="TEST_CREATIVE",
        status="PENDING",
        rationale="Foreign",
    )
    attempt = PublicationAttempt(
        post_id=post.id,
        profile_id=PROFILE_B,
        platform="instagram",
        status="UNKNOWN",
    )
    db.add_all([option, recommendation, attempt])
    db.commit()

    ids = {
        "asset": asset.id,
        "post": post.id,
        "session": session.id,
        "slot": slot.id,
        "job": job.id,
        "option": option.id,
        "recommendation": recommendation.id,
        "attempt": attempt.id,
        "connection": connection.id,
    }
    db.close()
    return ids


def test_api_blocks_cross_workspace_ids_and_lists():
    ids = _seed_foreign_workspace()
    try:
        with TestClient(app) as client:
            blocked = [
                ("get", f"/api/analytics/{PROFILE_B}", None),
                ("get", f"/api/calendar/{PROFILE_B}", None),
                ("get", f"/api/review/{PROFILE_B}", None),
                ("get", f"/api/quality/{ids['asset']}", None),
                ("get", f"/api/sessions/{ids['session']}", None),
                ("patch", f"/api/slots/{ids['slot']}/schedule", {"scheduled_for": datetime.utcnow().isoformat()}),
                ("post", f"/api/review/options/{ids['option']}/reject", None),
                ("post", f"/api/ads/recommendations/{ids['recommendation']}/decision", {"decision": "REJECT"}),
                ("post", f"/api/posts/{ids['post']}/publish", None),
                ("post", f"/api/publication/attempts/{ids['attempt']}/resolve?action=retry", None),
                ("post", f"/api/jobs/{ids['job']}/complete", {}),
                ("get", f"/api/provider-connections/{ids['connection']}", None),
                ("post", f"/api/provider-connections/{ids['connection']}/disconnect", None),
                ("post", f"/api/provider-connections/{ids['connection']}/reconnect", None),
            ]
            for method, url, payload in blocked:
                response = getattr(client, method)(url, json=payload) if payload is not None else getattr(client, method)(url)
                assert response.status_code in {403, 404}, (method, url, response.status_code, response.text)

            sessions = client.get("/api/sessions")
            assert sessions.status_code == 200
            assert ids["session"] not in {row["id"] for row in sessions.json()}

            connections = client.get("/api/provider-connections")
            assert connections.status_code == 200
            assert ids["connection"] not in {row["id"] for row in connections.json()}

            unknown = client.get("/api/publication/unknown")
            assert unknown.status_code == 200
            assert ids["attempt"] not in {row["id"] for row in unknown.json()}

            health = client.get("/api/system/health")
            assert health.status_code == 200
            assert PROFILE_B not in {row["id"] for row in health.json()["profiles"]}
            assert ids["connection"] not in {
                row["id"] for row in health.json()["provider_connections"]["items"]
            }

            claim = client.post("/api/jobs/claim")
            assert claim.status_code == 200

            run_due = client.post("/api/scheduler/run-due")
            assert run_due.status_code == 200

        with SessionLocal() as db:
            assert db.get(PipelineJob, ids["job"]).status == "PENDING"
            assert db.get(Post, ids["post"]).status == "SCHEDULED"
    finally:
        with SessionLocal() as db:
            _cleanup(db)


def test_untrusted_workspace_header_cannot_switch_tenant():
    _seed_foreign_workspace()
    try:
        with TestClient(app) as client:
            response = client.get("/api/profiles", headers={"X-Workspace-ID": WORKSPACE_B})
            assert response.status_code in {403, 404}
    finally:
        with SessionLocal() as db:
            _cleanup(db)
