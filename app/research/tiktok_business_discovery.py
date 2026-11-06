from __future__ import annotations

import os
from datetime import datetime
from urllib.parse import quote_plus

import httpx

from .base import Signal


class TikTokBusinessDiscoveryProvider:
    """Commercial TikTok trend discovery through the official API for Business.

    This adapter intentionally uses a dedicated access token/business ID instead
    of the Content Posting API token. Discovery authorization and scopes are
    separate concerns and should not be conflated.
    """

    key = "tiktok_business_discovery"
    endpoint = "https://business-api.tiktok.com/open_api/v1.3/discovery/trending/search/"

    def available(self) -> bool:
        return bool(
            os.getenv("TIKTOK_DISCOVERY_ACCESS_TOKEN", "").strip()
            and os.getenv("TIKTOK_DISCOVERY_BUSINESS_ID", "").strip()
        )

    def collect(self, topics: list[str], region: str = "PL", limit: int = 20):
        token = os.getenv("TIKTOK_DISCOVERY_ACCESS_TOKEN", "").strip()
        business_id = os.getenv("TIKTOK_DISCOVERY_BUSINESS_ID", "").strip()
        if not token or not business_id:
            raise RuntimeError(
                "TikTok Discovery wymaga TIKTOK_DISCOVERY_ACCESS_TOKEN "
                "i TIKTOK_DISCOVERY_BUSINESS_ID"
            )

        personalized = os.getenv(
            "TIKTOK_DISCOVERY_PERSONALIZED", "false"
        ).strip().lower() in {"1", "true", "yes"}

        response = httpx.get(
            self.endpoint,
            headers={"Access-Token": token, "Accept": "application/json"},
            params={
                "business_id": business_id,
                "is_personalized": str(personalized).lower(),
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        code = payload.get("code")
        if code not in (0, "0", None):
            raise RuntimeError(
                f"TikTok Discovery API error {code}: {payload.get('message') or 'unknown error'}"
            )

        keywords = ((payload.get("data") or {}).get("search_keywords") or [])
        out = []
        for index, value in enumerate(keywords[: max(1, min(limit, 20))], start=1):
            keyword = " ".join(str(value or "").split()).strip()
            if not keyword:
                continue
            # The endpoint is already rank-ordered, but does not expose absolute
            # search volume. Preserve rank as evidence and avoid inventing volume.
            score = max(52.5, 100.0 - 2.5 * (index - 1))
            out.append(
                Signal(
                    source=self.key,
                    signal_type="short_video_discovery",
                    topic=keyword,
                    summary=(
                        f"TikTok Business Discovery: trendująca fraza wyszukiwania "
                        f"#{index} w top 20."
                    ),
                    source_url=f"https://www.tiktok.com/search?q={quote_plus(keyword)}",
                    # This endpoint does not expose a country filter. Do not
                    # mislabel the evidence with the profile's requested region.
                    region="",
                    score=round(score, 2),
                    confidence=0.82 if personalized else 0.76,
                    observed_at=datetime.utcnow(),
                    raw={
                        "rank": index,
                        "personalized": personalized,
                        "requested_region": region,
                        "region_limited": False,
                        "method": "TikTok API for Business Discovery trending search keywords",
                        "limitation": "No search volume or engagement counts are inferred.",
                    },
                )
            )
        return out
