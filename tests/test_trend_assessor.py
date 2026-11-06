from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Profile, ResearchSignal
from app.research.trend_assessor import assess_trends


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    db.add(Profile(id="trend_profile", workspace_id="default_workspace", name="Trend", profile_type="brand"))
    db.commit()
    return db


def _signal(db, source, topic, score, confidence, observed_at, signal_type="search_interest", raw=None):
    row = ResearchSignal(
        profile_id="trend_profile",
        source=source,
        signal_type=signal_type,
        topic=topic,
        summary=topic,
        source_url=f"https://example.com/{source}",
        region="PL",
        score=score,
        confidence=confidence,
        observed_at=observed_at,
        raw_json=__import__("json").dumps(raw or {}),
    )
    db.add(row)
    db.commit()
    return row


def test_cross_source_variants_cluster_into_confirmed_breakout():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "serpapi_trends", "Tesla Roadster", 92, 0.90, now, raw={"current": 92, "baseline": 48})
    _signal(db, "brave_news", "new Tesla Roadster launch", 88, 0.82, now, signal_type="news_momentum", raw={"momentum_percent": 70})

    result = assess_trends(db, "trend_profile", window_days=7)
    item = result["items"][0]

    assert item["confirmed"] is True
    assert item["source_count"] == 2
    assert set(item["sources"]) == {"serpapi_trends", "brave_news"}
    assert item["status"] in {"BREAKOUT", "TRENDING"}
    assert item["direction"] == "rising"
    assert item["trend_score"] >= 65


def test_single_source_cannot_be_global_trending():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "serpapi_discovery", "#AirFryerRecipes trend", 100, 0.95, now, signal_type="rising_query", raw={"growth": 400})

    item = assess_trends(db, "trend_profile", window_days=7)["items"][0]

    assert item["source_count"] == 1
    assert item["confirmed"] is False
    assert item["status"] not in {"TRENDING", "BREAKOUT"}


def test_repeated_falling_scores_mark_topic_as_cooling():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "serpapi_trends", "Dubai chocolate", 90, 0.9, now - timedelta(days=6))
    _signal(db, "serpapi_trends", "Dubai chocolate", 40, 0.9, now)
    _signal(db, "brave_news", "Dubai chocolate trend", 78, 0.8, now - timedelta(days=6), signal_type="news_momentum")
    _signal(db, "brave_news", "Dubai chocolate", 35, 0.8, now, signal_type="news_momentum")

    item = assess_trends(db, "trend_profile", window_days=14)["items"][0]

    assert item["direction"] == "cooling"
    assert item["status"] == "COOLING"
    assert item["momentum"] < 0


def test_expired_signal_is_ignored():
    db = _db()
    now = datetime.utcnow()
    row = _signal(db, "brave_news", "Old event", 100, 1.0, now - timedelta(days=2), signal_type="news_momentum")
    row.valid_until = now - timedelta(hours=1)
    db.add(row)
    db.commit()

    result = assess_trends(db, "trend_profile", window_days=7)
    assert result["items"] == []


def test_legacy_unscoped_gdelt_signal_is_ignored():
    db = _db()
    now = datetime.utcnow()
    _signal(
        db,
        "gdelt_news",
        "lifestyle",
        80,
        0.9,
        now,
        signal_type="news_momentum",
        raw={"momentum_percent": 60},
    )

    result = assess_trends(db, "trend_profile", window_days=7)
    assert result["items"] == []


def test_region_scoped_gdelt_signal_is_allowed():
    db = _db()
    now = datetime.utcnow()
    _signal(
        db,
        "gdelt_news",
        "AI video",
        80,
        0.9,
        now,
        signal_type="news_momentum",
        raw={"momentum_percent": 60, "region_limited": True},
    )

    result = assess_trends(db, "trend_profile", window_days=7, region="PL")
    assert len(result["items"]) == 1


def test_fresh_three_source_brave_evidence_confirms_without_history():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "AI video", 55, 0.65, now, signal_type="news_momentum")
    _signal(db, "brave_reddit", "AI video", 60, 0.52, now, signal_type="community_discovery")
    _signal(db, "brave_tiktok", "AI video", 50, 0.48, now, signal_type="short_video_discovery")

    item = assess_trends(db, "trend_profile", window_days=7)["items"][0]

    assert item["source_count"] == 3
    assert item["confirmed"] is True
    assert item["confidence"] == 0.55
    assert item["status"] == "WATCH"


def test_evidence_list_uses_latest_row_per_source():
    db = _db()
    now = datetime.utcnow()
    _signal(db, "brave_news", "AI video", 50, 0.60, now - timedelta(minutes=2), signal_type="news_momentum")
    newest_news = _signal(db, "brave_news", "AI video", 55, 0.65, now, signal_type="news_momentum")
    _signal(db, "brave_tiktok", "AI video", 50, 0.48, now, signal_type="short_video_discovery")

    item = assess_trends(db, "trend_profile", window_days=7)["items"][0]

    assert len(item["evidence"]) == 2
    assert {row["source"] for row in item["evidence"]} == {"brave_news", "brave_tiktok"}
    assert next(row for row in item["evidence"] if row["source"] == "brave_news")["id"] == newest_news.id


def test_same_day_evidence_does_not_decay_confirmation():
    db = _db()
    now = datetime.utcnow()
    observed = now - timedelta(minutes=30)
    _signal(db, "brave_news", "AI video", 55, 0.65, observed, signal_type="news_momentum")
    _signal(db, "brave_reddit", "AI video", 60, 0.52, observed, signal_type="community_discovery")
    _signal(db, "brave_tiktok", "AI video", 50, 0.48, observed, signal_type="short_video_discovery")

    item = assess_trends(db, "trend_profile", window_days=7)["items"][0]

    assert item["confidence"] == 0.55
    assert item["confirmed"] is True


def test_freshness_starts_decaying_after_one_day():
    db = _db()
    now = datetime.utcnow()
    row = _signal(db, "brave_news", "Older topic", 80, 0.8, now - timedelta(days=2), signal_type="news_momentum")

    from app.research.trend_assessor import _freshness

    assert 0.90 < _freshness(row, now) < 1.0
