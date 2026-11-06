from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Profile, ResearchSignal
from app.research.trend_assessor import assess_trends
from app.services import analytics_service, strategy_engine


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    db.add(Profile(id="hardening_profile", workspace_id="default_workspace", name="Hardening", profile_type="brand"))
    db.commit()
    return db


def _signal(
    db,
    source,
    topic,
    score,
    confidence,
    observed_at,
    signal_type="news_momentum",
    raw=None,
):
    row = ResearchSignal(
        profile_id="hardening_profile",
        source=source,
        signal_type=signal_type,
        topic=topic,
        summary=topic,
        source_url=f"https://example.com/{source}/{topic}",
        region="PL",
        score=score,
        confidence=confidence,
        observed_at=observed_at,
        raw_json=__import__("json").dumps(raw or {}),
    )
    db.add(row)
    db.commit()
    return row


def test_strategy_uses_assessed_trend_scale_instead_of_raw_provider_sum():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "AI video", 55, 0.65, now)
    _signal(db, "brave_reddit", "AI video", 60, 0.52, now, "community_discovery")
    _signal(db, "brave_tiktok", "AI video", 50, 0.48, now, "short_video_discovery")

    assessed = assess_trends(db, "hardening_profile", window_days=120, region="PL")["items"][0]
    strategy = strategy_engine.build_strategy(db, "hardening_profile", 30)
    theme = next(row for row in strategy["themes"] if row["theme"] == "ai video")

    assert theme["market_score"] == assessed["trend_score"]
    assert 0 <= theme["market_score"] <= 100
    assert theme["trend_status"] == assessed["status"] == "WATCH"
    assert theme["trend_confirmed"] is True
    assert theme["market_influence"] == 0.25


def test_unconfirmed_watch_only_gets_small_exploration_influence():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "weak topic", 55, 0.50, now)
    _signal(db, "brave_tiktok", "weak topic", 50, 0.40, now, "short_video_discovery")

    strategy = strategy_engine.build_strategy(db, "hardening_profile", 30)
    theme = next(row for row in strategy["themes"] if row["theme"] == "weak topic")

    assert theme["trend_status"] == "WATCH"
    assert theme["trend_confirmed"] is False
    assert 0 < theme["market_influence"] < 0.10


def test_cooling_trend_reduces_strategy_market_component():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "serpapi_trends", "Cooling topic", 90, 0.90, now - timedelta(days=6), "search_interest")
    _signal(db, "serpapi_trends", "Cooling topic", 40, 0.90, now, "search_interest")
    _signal(db, "brave_news", "Cooling topic", 80, 0.80, now - timedelta(days=6), raw={"momentum_percent": -60})
    _signal(db, "brave_news", "Cooling topic", 35, 0.80, now, raw={"momentum_percent": -60})

    strategy = strategy_engine.build_strategy(db, "hardening_profile", 30)
    theme = next(row for row in strategy["themes"] if row["theme"] == "cooling topic")

    assert theme["trend_status"] == "COOLING"
    assert theme["trend_confirmed"] is True
    assert theme["market_influence"] < 0
    assert theme["market_component"] < 0


def test_analytics_research_signals_show_latest_row_per_source_and_topic():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "AI video", 40, 0.60, now - timedelta(minutes=10))
    latest = _signal(db, "brave_news", "AI video", 55, 0.65, now)
    _signal(db, "brave_reddit", "AI video", 60, 0.52, now, "community_discovery")

    analytics = analytics_service.build_analytics(db, "hardening_profile", 90)
    rows = [row for row in analytics["signals"] if row["topic"] == "AI video"]

    assert len(rows) == 2
    news = next(row for row in rows if row["source"] == "brave_news")
    assert news["score"] == latest.score
    assert news["observed_at"] == latest.observed_at


def test_trend_api_timestamps_are_explicit_utc():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "AI video", 55, 0.65, now)
    result = assess_trends(db, "hardening_profile", window_days=7, region="PL")
    item = result["items"][0]

    assert result["generated_at"].utcoffset() == timedelta(0)
    assert item["latest_observed_at"].utcoffset() == timedelta(0)
    assert item["evidence"][0]["observed_at"].utcoffset() == timedelta(0)
