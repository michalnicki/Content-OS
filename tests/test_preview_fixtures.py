from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import AdRecommendation, Asset, EditorialSlot, PerformanceSnapshot, ReviewOption
from app.preview_fixtures import FIXTURE_SOURCE, PREVIEW_PROFILE_ID, reseed_preview_fixtures
from app.seed import seed
from app.services import ads_service, analytics_service, calendar_service, review_service


def test_preview_fixture_namespace_is_complete_and_resettable(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", "true")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed(db)
        assert db.scalar(select(Asset).where(Asset.source == FIXTURE_SOURCE)) is not None
        assert db.scalar(select(ReviewOption.id).join(EditorialSlot).where(
            EditorialSlot.profile_id == PREVIEW_PROFILE_ID
        )) is not None
        assert db.scalar(select(PerformanceSnapshot.id).where(
            PerformanceSnapshot.external_content_id.startswith("preview-fixture-")
        )) is not None
        assert db.scalar(select(AdRecommendation.id).where(
            AdRecommendation.rationale.startswith("DEMO_FIXTURE:")
        )) is not None

        review = review_service.list_review_groups(db, PREVIEW_PROFILE_ID)
        assert review and review[0]["options"][0]["assets"]
        assert review[0]["options"][0]["assets"][0]["preview_url"].startswith("/api/assets/")
        assert calendar_service.build_calendar(db, PREVIEW_PROFILE_ID)["items"]
        assert analytics_service.build_analytics(db, PREVIEW_PROFILE_ID)["kpis"]["views"] > 0
        assert ads_service.summary(db, PREVIEW_PROFILE_ID)["pending_recommendations"] == 1

        reseed_preview_fixtures(db)
        assert db.scalar(select(Asset).where(Asset.source == FIXTURE_SOURCE)) is not None
        assert db.scalar(select(AdRecommendation).where(
            AdRecommendation.rationale.startswith("DEMO_FIXTURE:")
        )) is not None

    root = Path(__file__).resolve().parents[1]
    assert (root / "app" / "static" / "demo-fixtures" / "studio-vase.png").is_file()
    assert (root / "app" / "static" / "demo-fixtures" / "pasta-table.png").is_file()
