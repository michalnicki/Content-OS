from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.database import Base
from app.models import AuditEvent, Profile, User, Workspace, WorkspaceMember, WorkspaceRole
from app.preview_fixtures import PREVIEW_PROFILE_ID
from app.seed import seed
from app.services import db_migrations, workspace_scope
from app.services.tenancy import (
    DEFAULT_USER_ID, DEFAULT_WORKSPACE_ID, PREVIEW_USER_ID, PREVIEW_WORKSPACE_ID,
    TenantAccessDenied, ensure_default_tenant, resolve_context,
)


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine, Session(engine)


def test_existing_profile_migrates_to_default_workspace_without_deletion():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE profiles (
                id VARCHAR(64) PRIMARY KEY, name VARCHAR(120) NOT NULL,
                profile_type VARCHAR(64), description TEXT, tone_prompt TEXT,
                media_folder VARCHAR(500), active BOOLEAN, created_at DATETIME
            )
        """))
        conn.execute(text("""
            INSERT INTO profiles(id,name,profile_type,description,tone_prompt,media_folder,active,created_at)
            VALUES ('legacy','Legacy','brand','','','legacy/inbox',1,CURRENT_TIMESTAMP)
        """))
        conn.execute(text("""
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL
            )
        """))
        conn.execute(text("INSERT INTO schema_migrations VALUES (1,'baseline','now'),(2,'creator','now')"))
    Base.metadata.create_all(engine)
    result = db_migrations.apply(engine)
    assert result["applied"] == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    with engine.begin() as conn:
        row = conn.execute(text("SELECT id,workspace_id FROM profiles WHERE id='legacy'")).one()
        assert tuple(row) == ("legacy", DEFAULT_WORKSPACE_ID)
        assert conn.execute(text("SELECT COUNT(*) FROM profiles")).scalar_one() == 1


def test_default_seed_and_preview_are_assigned_to_separate_workspaces(monkeypatch):
    _, db = _session()
    with db:
        monkeypatch.delenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", raising=False)
        seed(db)
        assert db.get(Profile, "michal").workspace_id == DEFAULT_WORKSPACE_ID
        assert db.get(Profile, PREVIEW_PROFILE_ID) is None

        monkeypatch.setenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", "true")
        seed(db)
        preview = db.get(Profile, PREVIEW_PROFILE_ID)
        assert preview.workspace_id == PREVIEW_WORKSPACE_ID
        assert db.get(Workspace, PREVIEW_WORKSPACE_ID).kind == "preview"
        assert resolve_context(
            db, user_id=PREVIEW_USER_ID, workspace_id=PREVIEW_WORKSPACE_ID,
        ).role == WorkspaceRole.OWNER.value
        assert db.get(Profile, "michal").workspace_id == DEFAULT_WORKSPACE_ID


def test_workspace_reads_and_mutations_cannot_cross_tenants():
    _, db = _session()
    with db:
        ctx_a = ensure_default_tenant(db)
        user_b = User(id="user_b", email="b@example.invalid", display_name="B")
        workspace_b = Workspace(id="workspace_b", name="B", slug="b", kind="customer")
        db.add_all([user_b, workspace_b])
        db.flush()
        db.add(WorkspaceMember(
            workspace_id="workspace_b", user_id="user_b", role=WorkspaceRole.OWNER.value,
        ))
        db.add_all([
            Profile(id="profile_a", workspace_id=DEFAULT_WORKSPACE_ID, name="A"),
            Profile(id="profile_b", workspace_id="workspace_b", name="B"),
        ])
        db.commit()
        ctx_b = resolve_context(db, user_id="user_b", workspace_id="workspace_b")

        assert [p.id for p in workspace_scope.list_profiles(db, ctx_a)] == ["profile_a"]
        assert [p.id for p in workspace_scope.list_profiles(db, ctx_b)] == ["profile_b"]
        assert workspace_scope.get_profile(db, ctx_a, "profile_b") is None
        try:
            workspace_scope.update_profile(db, ctx_a, "profile_b", name="stolen")
        except TenantAccessDenied:
            pass
        else:
            raise AssertionError("cross-workspace mutation unexpectedly succeeded")
        assert db.get(Profile, "profile_b").name == "B"
        try:
            resolve_context(db, user_id=DEFAULT_USER_ID, workspace_id="workspace_b")
        except TenantAccessDenied:
            pass
        else:
            raise AssertionError("untrusted workspace id bypassed membership")


def test_membership_roles_and_audit_attribution():
    _, db = _session()
    with db:
        owner = ensure_default_tenant(db)
        for role in WorkspaceRole:
            user = User(
                id=f"user_{role.value}", email=f"{role.value}@example.invalid",
                display_name=role.value,
            )
            db.add(user)
            db.flush()
            member = workspace_scope.add_member(db, owner, user_id=user.id, role=role.value)
            assert member.role == role.value
            assert resolve_context(
                db, user_id=user.id, workspace_id=DEFAULT_WORKSPACE_ID,
            ).role == role.value

        reviewer = resolve_context(
            db, user_id="user_reviewer", workspace_id=DEFAULT_WORKSPACE_ID,
        )
        try:
            workspace_scope.create_profile(db, reviewer, id="forbidden", name="No")
        except TenantAccessDenied:
            pass
        else:
            raise AssertionError("reviewer unexpectedly mutated a profile")

        created = workspace_scope.create_profile(db, owner, id="audited", name="Audited")
        assert created.workspace_id == DEFAULT_WORKSPACE_ID
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "profile.created"))
        assert event.workspace_id == DEFAULT_WORKSPACE_ID
        assert event.actor_user_id == DEFAULT_USER_ID
