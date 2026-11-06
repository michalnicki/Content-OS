from unittest.mock import Mock, patch

from app.research.serpapi_trending_now import SerpApiTrendingNowProvider


def _response(payload):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


def test_trending_now_discovers_active_queries_without_topic_seeds(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "serp")
    provider = SerpApiTrendingNowProvider()

    payload = {
        "trending_searches": [
            {
                "query": "nano banana pro",
                "start_timestamp": 1794000000,
                "active": True,
                "search_volume": 20000,
                "increase_percentage": 1000,
                "categories": [{"id": 18, "name": "Technology"}],
                "trend_breakdown": ["nano banana image model", "google ai image"],
                "serpapi_google_trends_link": "https://serpapi.com/example-trends",
                "serpapi_news_link": "https://serpapi.com/example-news",
            },
            {
                "query": "old finished trend",
                "active": False,
                "search_volume": 500000,
                "increase_percentage": 2000,
            },
            {
                "query": "smaller active trend",
                "active": True,
                "search_volume": 2000,
                "increase_percentage": 200,
            },
        ]
    }

    with patch(
        "app.research.serpapi_trending_now.httpx.get",
        return_value=_response(payload),
    ) as get:
        rows = provider.collect([], region="PL", limit=10)

    assert provider.available() is True
    assert [row.topic for row in rows] == ["nano banana pro", "smaller active trend"]
    assert rows[0].signal_type == "rising_query"
    assert rows[0].region == "PL"
    assert rows[0].confidence == 0.90
    assert rows[0].raw["search_volume"] == 20000
    assert rows[0].raw["growth"] == 1000
    assert rows[0].raw["categories"] == ["Technology"]
    assert rows[0].raw["trend_breakdown"] == ["nano banana image model", "google ai image"]
    assert rows[0].source_url == "https://serpapi.com/example-trends"
    assert rows[0].score > rows[1].score

    params = get.call_args.kwargs["params"]
    assert params["engine"] == "google_trends_trending_now"
    assert params["geo"] == "PL"
    assert params["hours"] == "24"
    assert params["only_active"] == "true"
    assert params["hl"] == "pl"
    assert params["api_key"] == "serp"


def test_trending_now_surfaces_provider_error(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "serp")
    provider = SerpApiTrendingNowProvider()

    with patch(
        "app.research.serpapi_trending_now.httpx.get",
        return_value=_response({"error": "Google Trends upstream unavailable"}),
    ):
        try:
            provider.collect([], region="PL", limit=20)
        except RuntimeError as exc:
            assert "upstream unavailable" in str(exc)
        else:
            raise AssertionError("provider should surface SerpAPI errors")
