from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import httpx

from .base import Signal


class GdeltNewsProvider:
    key = "gdelt_news"

    _SOURCE_COUNTRIES = {
        "PL": "poland",
        "US": "unitedstates",
        "GB": "unitedkingdom",
        "DE": "germany",
        "FR": "france",
        "ES": "spain",
        "IT": "italy",
        "SE": "sweden",
        "NO": "norway",
        "DK": "denmark",
        "NL": "netherlands",
        "CZ": "czechrepublic",
        "SK": "slovakia",
    }

    def _query(self, topic: str, region: str) -> tuple[str, bool]:
        country = self._SOURCE_COUNTRIES.get(str(region or "").upper())
        if country:
            return f'"{topic}" sourcecountry:{country}', True
        return f'"{topic}"', False

    def available(self) -> bool:
        return True

    def _timeline(self, topic: str, region: str = "") -> tuple[float, dict]:
        r = httpx.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query": self._query(topic, region)[0],
                "mode": "timelinevolraw",
                "format": "json",
                "timespan": "14d",
            },
            timeout=25,
        )
        r.raise_for_status()
        data = r.json()
        series = []
        for block in data.get("timeline") or data.get("Timeline") or []:
            if isinstance(block, dict):
                series.extend(block.get("data") or [])
        values = []
        for item in series:
            if not isinstance(item, dict):
                continue
            raw = item.get("value")
            try:
                values.append(float(raw))
            except Exception:
                continue
        if not values:
            return 0.0, data
        split = max(1, len(values) // 2)
        early = sum(values[:split]) / max(1, len(values[:split]))
        late = sum(values[split:]) / max(1, len(values[split:]))
        momentum = ((late + 1.0) / (early + 1.0) - 1.0) * 100.0
        return max(-100.0, min(300.0, momentum)), data

    def _articles(self, topic: str, limit: int = 5, region: str = "") -> list[dict]:
        r = httpx.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query": self._query(topic, region)[0],
                "mode": "artlist",
                "format": "json",
                "timespan": "7d",
                "maxrecords": str(max(1, min(limit, 20))),
                "sort": "hybridrel",
            },
            timeout=25,
        )
        r.raise_for_status()
        data = r.json()
        rows = data.get("articles") or data.get("Articles") or []
        out = []
        for x in rows[:limit]:
            if not isinstance(x, dict):
                continue
            out.append(
                {
                    "title": x.get("title"),
                    "url": x.get("url"),
                    "domain": x.get("domain"),
                    "language": x.get("language"),
                    "seendate": x.get("seendate"),
                }
            )
        return out

    def collect(self, topics: list[str], region: str = "PL", limit: int = 20):
        per_topic = max(1, min(5, limit))
        selected = []
        for value in topics[:per_topic]:
            topic = (value or "").strip()
            if len(topic) >= 3 and topic not in selected:
                selected.append(topic)

        if not selected:
            return []

        # GDELT requires two independent calls per topic. They used to execute
        # sequentially, making one research refresh take up to 10 x 25 seconds.
        # Run all network calls concurrently and combine only completed evidence.
        timelines: dict[str, tuple[float, dict]] = {}
        articles_by_topic: dict[str, list[dict]] = {}

        max_workers = max(1, min(10, len(selected) * 2))
        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gdelt") as pool:
            future_meta = {}
            for topic in selected:
                future_meta[pool.submit(self._timeline, topic, region)] = ("timeline", topic)
                future_meta[pool.submit(self._articles, topic, 5, region)] = ("articles", topic)

            for future in as_completed(future_meta):
                kind, topic = future_meta[future]
                try:
                    result = future.result()
                except Exception:
                    continue
                if kind == "timeline":
                    timelines[topic] = result
                else:
                    articles_by_topic[topic] = result

        signals = []
        for topic in selected:
            if topic not in timelines and topic not in articles_by_topic:
                continue
            momentum, raw = timelines.get(topic, (0.0, {}))
            articles = articles_by_topic.get(topic, [])
            query, region_limited = self._query(topic, region)
            confidence = min(0.9, 0.45 + 0.08 * len(articles))
            if topic not in timelines:
                confidence = min(confidence, 0.55)
            top_url = articles[0].get("url", "") if articles else ""
            score = max(0.0, 50.0 + momentum)
            signals.append(
                Signal(
                    source=self.key,
                    signal_type="news_momentum",
                    topic=topic,
                    summary=(
                        f"GDELT: zmiana wolumenu newsowego ~{momentum:+.1f}% między "
                        f"połowami ostatnich 14 dni; {len(articles)} przykładowych artykułów."
                    ),
                    source_url=top_url or "https://www.gdeltproject.org/",
                    region=region if region_limited else "",
                    score=round(score, 2),
                    confidence=confidence,
                    observed_at=datetime.utcnow(),
                    raw={
                        "momentum_percent": round(momentum, 2),
                        "articles": articles,
                        "timeline_available": topic in timelines,
                        "article_sample_available": topic in articles_by_topic,
                        "query": query,
                        "region_limited": region_limited,
                    },
                )
            )

        return sorted(signals, key=lambda s: s.score or 0, reverse=True)[:limit]
