from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import (
    AdRecommendation, Asset, EditorialSlot, PerformanceSnapshot, Post, Profile,
    ProfilePolicy, ProviderConnection, ReviewOption,
)
from app.preview_fixtures import FIXTURE_SOURCE, PREVIEW_PROFILE_ID, reseed_preview_fixtures, reset_preview_fixtures
from app.seed import seed
from app.services.tenancy import DEFAULT_WORKSPACE_ID, PREVIEW_WORKSPACE_ID
from app.services import ads_service, analytics_service, calendar_service, review_service


def _new_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_preview_fixture_namespace_is_complete_resettable_and_never_reuses_real_profile(monkeypatch):
    with _new_session() as db:
        monkeypatch.delenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", raising=False)
        seed(db)
        real = db.get(Profile, "michal")
        real_identity = (real.name, real.description, real.media_folder)
        real_policy = db.get(ProfilePolicy, "michal")
        real_policy_state = (
            real_policy.autonomy_enabled,
            real_policy.analytics_enabled,
            real_policy.publishing_enabled,
        )

        monkeypatch.setenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", "true")
        seed(db)
        preview = db.get(Profile, PREVIEW_PROFILE_ID)
        assert preview is not None
        assert preview.id == "preview_demo"
        assert preview.name == "Demo · Studio North"
        assert preview.profile_type == "preview_fixture"
        assert preview.workspace_id == PREVIEW_WORKSPACE_ID
        assert real.workspace_id == DEFAULT_WORKSPACE_ID
        assert (real.name, real.description, real.media_folder) == real_identity
        assert (
            db.get(ProfilePolicy, "michal").autonomy_enabled,
            db.get(ProfilePolicy, "michal").analytics_enabled,
            db.get(ProfilePolicy, "michal").publishing_enabled,
        ) == real_policy_state

        assert {row.profile_id for row in db.scalars(select(Asset).where(Asset.source == FIXTURE_SOURCE))} == {PREVIEW_PROFILE_ID}
        assert {row.profile_id for row in db.scalars(select(Post).where(Post.title.startswith("DEMO_FIXTURE:")))} == {PREVIEW_PROFILE_ID}
        assert {row.profile_id for row in db.scalars(select(EditorialSlot).where(
            EditorialSlot.slot_key.startswith("preview-fixture-")
        ))} == {PREVIEW_PROFILE_ID}
        assert {row.profile_id for row in db.scalars(select(PerformanceSnapshot).where(
            PerformanceSnapshot.external_content_id.startswith("preview-fixture-")
        ))} == {PREVIEW_PROFILE_ID}
        assert {row.profile_id for row in db.scalars(select(AdRecommendation).where(
            AdRecommendation.rationale.startswith("DEMO_FIXTURE:")
        ))} == {PREVIEW_PROFILE_ID}
        assert db.scalar(select(ReviewOption.id).join(EditorialSlot).where(
            EditorialSlot.profile_id == PREVIEW_PROFILE_ID
        )) is not None
        connection = db.scalar(select(ProviderConnection).where(
            ProviderConnection.profile_id == PREVIEW_PROFILE_ID
        ))
        assert connection is not None
        assert connection.workspace_id == PREVIEW_WORKSPACE_ID
        assert connection.provider == "fake"
        assert connection.status == "connected"

        review = review_service.list_review_groups(db, PREVIEW_PROFILE_ID)
        assert review and review[0]["options"][0]["assets"]
        assert review[0]["options"][0]["assets"][0]["preview_url"].startswith("/api/assets/")
        assert calendar_service.build_calendar(db, PREVIEW_PROFILE_ID)["items"]
        assert analytics_service.build_analytics(db, PREVIEW_PROFILE_ID)["kpis"]["views"] > 0
        assert ads_service.summary(db, PREVIEW_PROFILE_ID)["pending_recommendations"] == 1

        reset_preview_fixtures(db)
        assert db.get(Profile, PREVIEW_PROFILE_ID) is None
        assert db.scalar(select(ProviderConnection).where(
            ProviderConnection.profile_id == PREVIEW_PROFILE_ID
        )) is None
        assert db.scalar(select(Asset).where(Asset.source == FIXTURE_SOURCE)) is None
        assert db.get(Profile, "michal") is not None
        assert db.get(Profile, "michal").workspace_id == DEFAULT_WORKSPACE_ID
        assert (db.get(Profile, "michal").name, db.get(Profile, "michal").description, db.get(Profile, "michal").media_folder) == real_identity

        reseed_preview_fixtures(db)
        assert db.get(Profile, PREVIEW_PROFILE_ID) is not None

    root = Path(__file__).resolve().parents[1]
    assert (root / "app" / "static" / "demo-fixtures" / "studio-vase.png").is_file()
    assert (root / "app" / "static" / "demo-fixtures" / "pasta-table.png").is_file()
    app_js = (root / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "profile.id==='preview_demo'" in app_js


def test_normal_start_neither_creates_nor_exposes_preview_profile(monkeypatch):
    monkeypatch.delenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", raising=False)
    with _new_session() as db:
        seed(db)
        assert db.get(Profile, PREVIEW_PROFILE_ID) is None
        assert db.get(Profile, "michal") is not None
