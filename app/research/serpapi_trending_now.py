from __future__ import annotations

import math
import os
from datetime import datetime

import httpx

from .base import Signal


_LANGUAGE_BY_REGION = {
    "PL": "pl",
    "US": "en",
    "GB": "en",
    "DE": "de",
    "FR": "fr",
    "ES": "es",
    "IT": "it",
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _score(search_volume: float, increase_percentage: float) -> float:
    """Compress explicit Google Trends metrics into a 0..100 strength score."""
    volume_component = _clamp(math.log10(1.0 + max(0.0, search_volume)) / 6.0 * 100.0, 0.0, 100.0)
    growth_component = _clamp(math.log10(1.0 + max(0.0, increase_percentage)) / 3.0 * 100.0, 0.0, 100.0)
    return _clamp(0.60 * volume_component + 0.40 * growth_component, 0.0, 100.0)


class SerpApiTrendingNowProvider:
    """Seedless Google Trends Trending Now discovery through SerpAPI."""

    key = "serpapi_trending_now"

    def available(self) -> bool:
        return bool(os.getenv("SERPAPI_API_KEY", "").strip())

    def collect(self, topics: list[str], region: str = "PL", limit: int = 20):
        api_key = os.getenv("SERPAPI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Brak SERPAPI_API_KEY")

        normalized_region = str(region or "PL").strip().upper() or "PL"
        params = {
            "engine": "google_trends_trending_now",
            "geo": normalized_region,
            "hours": "24",
            "only_active": "true",
            "api_key": api_key,
        }
        language = _LANGUAGE_BY_REGION.get(normalized_region)
        if language:
            params["hl"] = language

        response = httpx.get(
            "https://serpapi.com/search.json",
            params=params,
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))

        out = []
        seen = set()
        for item in payload.get("trending_searches") or []:
            if item.get("active") is False:
                continue

            query = " ".join(str(item.get("query") or "").split()).strip()[:500]
            key = query.casefold()
            if not query or key in seen:
                continue
            seen.add(key)

            try:
                search_volume = max(0.0, float(item.get("search_volume") or 0))
            except Exception:
                search_volume = 0.0
            try:
                increase_percentage = max(0.0, float(item.get("increase_percentage") or 0))
            except Exception:
                increase_percentage = 0.0

            categories = [
                str(row.get("name") or "").strip()
                for row in (item.get("categories") or [])
                if isinstance(row, dict) and str(row.get("name") or "").strip()
            ]
            breakdown = [
                " ".join(str(value or "").split()).strip()
                for value in (item.get("trend_breakdown") or [])
                if str(value or "").strip()
            ][:12]

            start_timestamp = item.get("start_timestamp")
            valid_from = None
            try:
                if start_timestamp is not None:
                    valid_from = datetime.utcfromtimestamp(int(start_timestamp))
            except Exception:
                valid_from = None

            volume_text = f"{int(search_volume):,}".replace(",", " ")
            summary = (
                f"Google Trends Trending Now: {volume_text} wyszukiwań; "
                f"wzrost +{increase_percentage:.0f}%."
            )
            if categories:
                summary += f" Kategorie: {', '.join(categories[:3])}."

            out.append(
                Signal(
                    source=self.key,
                    signal_type="rising_query",
                    topic=query,
                    summary=summary,
                    source_url=str(
                        item.get("serpapi_google_trends_link")
                        or f"https://trends.google.com/trending?geo={normalized_region}"
                    ),
                    region=normalized_region,
                    score=round(_score(search_volume, increase_percentage), 2),
                    confidence=0.90,
                    observed_at=datetime.utcnow(),
                    valid_from=valid_from,
                    raw={
                        "search_volume": search_volume,
                        "increase_percentage": increase_percentage,
                        "growth": increase_percentage,
                        "active": bool(item.get("active", True)),
                        "categories": categories,
                        "trend_breakdown": breakdown,
                        "start_timestamp": start_timestamp,
                        "end_timestamp": item.get("end_timestamp"),
                        "serpapi_news_link": item.get("serpapi_news_link"),
                        "method": "SerpAPI Google Trends Trending Now",
                    },
                )
            )

        out.sort(key=lambda row: row.score or 0.0, reverse=True)
        return out[:limit]
