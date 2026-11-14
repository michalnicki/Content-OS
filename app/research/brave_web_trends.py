from __future__ import annotations

import os
from datetime import datetime

import httpx

from .base import Signal


class BraveWebTrendProvider:
    """Use Brave's own query classification as explicit trend evidence."""

    key = "brave_web_trends"

    def available(self) -> bool:
        return bool(os.getenv("BRAVE_SEARCH_API_KEY", "").strip())

    def collect(self, topics: list[str], region: str = "PL", limit: int = 20):
        key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
        if not key:
            raise RuntimeError("Brak BRAVE_SEARCH_API_KEY")

        headers = {"X-Subscription-Token": key, "Accept": "application/json"}
        out = []
        seeds = [x.strip()[:120] for x in topics if x.strip()][:8]
        per = max(3, min(10, limit // max(1, len(seeds))))

        for topic in seeds:
            try:
                response = httpx.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    headers=headers,
                    params={
                        "q": topic,
                        "freshness": "pw",
                        "country": region.upper(),
                        "count": per,
                        "safesearch": "moderate",
                        "text_decorations": "false",
                    },
                    timeout=30,
                )
                response.raise_for_status()
                payload = response.json()
                query = payload.get("query") or {}
                is_trending = bool(query.get("is_trending"))
                is_breaking = bool(query.get("is_news_breaking"))
                if not is_trending and not is_breaking:
                    continue

                rows = ((payload.get("web") or {}).get("results") or [])
                score = 100.0 if is_trending and is_breaking else 92.0 if is_trending else 84.0
                confidence = 0.90 if is_trending else 0.82
                flags = []
                if is_trending:
                    flags.append("trending")
                if is_breaking:
                    flags.append("breaking news")
                out.append(
                    Signal(
                        source=self.key,
                        signal_type="trend" if is_trending else "news_momentum",
                        topic=topic,
                        summary=f"Brave klasyfikuje zapytanie jako: {', '.join(flags)}.",
                        source_url=str(rows[0].get("url") or "") if rows else "",
                        region=region,
                        score=score,
                        confidence=confidence,
                        observed_at=datetime.utcnow(),
                        raw={
                            "is_trending": is_trending,
                            "is_news_breaking": is_breaking,
                            "results": [
                                {
                                    "title": x.get("title"),
                                    "url": x.get("url"),
                                    "age": x.get("age"),
                                    "description": x.get("description"),
                                }
                                for x in rows[:5]
                            ],
                        },
                    )
                )
            except Exception:
                continue

        return sorted(out, key=lambda x: x.score or 0, reverse=True)[:limit]
