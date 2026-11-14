from time import sleep, monotonic

from app.research.gdelt_news import GdeltNewsProvider


def test_gdelt_collect_parallelizes_topic_requests(monkeypatch):
    provider = GdeltNewsProvider()

    def fake_timeline(topic, region=""):
        sleep(0.12)
        return 10.0, {"topic": topic, "region": region}

    def fake_articles(topic, limit=5, region=""):
        sleep(0.12)
        return [{"title": topic, "url": f"https://example.com/{topic}", "region": region}]

    monkeypatch.setattr(provider, "_timeline", fake_timeline)
    monkeypatch.setattr(provider, "_articles", fake_articles)

    started = monotonic()
    rows = provider.collect(["one", "two", "three", "four", "five"], region="PL", limit=20)
    elapsed = monotonic() - started

    assert len(rows) == 5
    assert elapsed < 0.45
    assert all(row.raw["timeline_available"] for row in rows)
    assert all(row.raw["article_sample_available"] for row in rows)


def test_gdelt_applies_poland_source_filter(monkeypatch):
    provider = GdeltNewsProvider()
    seen = []

    class Response:
        def raise_for_status(self):
            return None
        def json(self):
            return {"timeline": [{"data": [{"value": 1}, {"value": 2}]}]}

    def fake_get(url, params, timeout):
        seen.append(params["query"])
        return Response()

    monkeypatch.setattr("app.research.gdelt_news.httpx.get", fake_get)
    provider._timeline("AI video", "PL")

    assert seen == ['"AI video" sourcecountry:poland']
