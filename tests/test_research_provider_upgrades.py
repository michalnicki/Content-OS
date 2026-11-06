from unittest.mock import Mock, patch

from app.research.brave_web_trends import BraveWebTrendProvider
from app.research.tiktok_business_discovery import TikTokBusinessDiscoveryProvider


def _response(payload):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


def test_tiktok_business_discovery_maps_ranked_keywords_without_fake_volume(monkeypatch):
    monkeypatch.setenv("TIKTOK_DISCOVERY_ACCESS_TOKEN", "token")
    monkeypatch.setenv("TIKTOK_DISCOVERY_BUSINESS_ID", "biz")
    monkeypatch.setenv("TIKTOK_DISCOVERY_PERSONALIZED", "false")
    provider = TikTokBusinessDiscoveryProvider()

    with patch(
        "app.research.tiktok_business_discovery.httpx.get",
        return_value=_response({
            "code": 0,
            "message": "OK",
            "data": {"search_keywords": ["labubu", "air fryer recipes", "bmw m5 touring"]},
        }),
    ) as get:
        rows = provider.collect(["food", "cars"], region="PL", limit=2)

    assert provider.available() is True
    assert [row.topic for row in rows] == ["labubu", "air fryer recipes"]
    assert rows[0].signal_type == "short_video_discovery"
    assert rows[0].region == ""
    assert rows[0].raw["rank"] == 1
    assert rows[0].raw["requested_region"] == "PL"
    assert rows[0].raw["region_limited"] is False
    assert "volume" not in rows[0].raw
    assert get.call_args.kwargs["params"]["business_id"] == "biz"
    assert get.call_args.kwargs["params"]["is_personalized"] == "false"


def test_tiktok_business_discovery_rejects_api_error(monkeypatch):
    monkeypatch.setenv("TIKTOK_DISCOVERY_ACCESS_TOKEN", "token")
    monkeypatch.setenv("TIKTOK_DISCOVERY_BUSINESS_ID", "biz")
    provider = TikTokBusinessDiscoveryProvider()

    with patch(
        "app.research.tiktok_business_discovery.httpx.get",
        return_value=_response({"code": 40001, "message": "scope missing", "data": {}}),
    ):
        try:
            provider.collect([], limit=20)
        except RuntimeError as exc:
            assert "scope missing" in str(exc)
        else:
            raise AssertionError("provider should surface TikTok API errors")


def test_brave_explicit_trend_flags_become_high_confidence_signal(monkeypatch):
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "brave")
    provider = BraveWebTrendProvider()

    with patch(
        "app.research.brave_web_trends.httpx.get",
        return_value=_response({
            "query": {"is_trending": True, "is_news_breaking": False},
            "web": {"results": [{"title": "Topic", "url": "https://example.com/topic"}]},
        }),
    ):
        rows = provider.collect(["electric cars"], region="PL", limit=5)

    assert len(rows) == 1
    assert rows[0].topic == "electric cars"
    assert rows[0].signal_type == "trend"
    assert rows[0].score >= 90
    assert rows[0].confidence >= 0.85
    assert rows[0].raw["is_trending"] is True


def test_brave_ignores_query_without_provider_trend_flags(monkeypatch):
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "brave")
    provider = BraveWebTrendProvider()

    with patch(
        "app.research.brave_web_trends.httpx.get",
        return_value=_response({
            "query": {"is_trending": False, "is_news_breaking": False},
            "web": {"results": [{"title": "Ordinary", "url": "https://example.com/ordinary"}]},
        }),
    ):
        assert provider.collect(["ordinary topic"], region="PL", limit=5) == []
