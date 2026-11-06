from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ResearchSignal

TREND_SIGNAL_TYPES = {
    "trend",
    "search_interest",
    "rising_query",
    "news_momentum",
    "community_momentum",
    "community_discovery",
    "short_video_discovery",
}

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "with",
    "new", "newest", "latest", "trend", "trending", "viral", "hashtag",
    "nowy", "nowa", "nowe", "najnowszy", "najnowsza", "trendujacy", "trendujaca",
}

_HALF_LIFE_DAYS = {
    "news_momentum": 10.0,
    "rising_query": 10.0,
    "community_momentum": 10.0,
    "community_discovery": 10.0,
    "short_video_discovery": 10.0,
    "search_interest": 21.0,
    "trend": 21.0,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _safe_float(value, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except Exception:
        return default


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _canonical_topic(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold().replace("#", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = [token for token in text.split() if len(token) > 1 and token not in _STOPWORDS]
    return " ".join(tokens)[:500]


def _same_cluster(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return False
    smaller, larger = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(smaller) >= 2 and smaller.issubset(larger):
        return True
    jaccard = len(ta & tb) / max(1, len(ta | tb))
    if jaccard >= 0.60:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.82


def _freshness(signal: ResearchSignal, now: datetime) -> float:
    if signal.valid_until and signal.valid_until < now:
        return 0.0
    if signal.valid_from and signal.valid_from > now:
        return 0.0
    age_days = max(0.0, (now - signal.observed_at).total_seconds() / 86400.0)
    # Same-day evidence is still fully fresh. Without a short grace period,
    # signals collected minutes apart can fall just below confirmation
    # thresholds because exponential decay starts immediately.
    if age_days <= 1.0:
        return 1.0
    half_life = _HALF_LIFE_DAYS.get((signal.signal_type or "").lower(), 21.0)
    return _clamp(0.5 ** ((age_days - 1.0) / half_life), 0.0, 1.0)


def _raw_payload(signal: ResearchSignal) -> dict:
    try:
        raw = json.loads(signal.raw_json or "{}")
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def _evidence_usable(signal: ResearchSignal, wanted_region: str = "") -> bool:
    raw = _raw_payload(signal)
    if signal.source == "gdelt_news":
        # Pre-region-filter GDELT rows were stored with the requested region
        # even when evidence came from global sources. Exclude that legacy
        # evidence instead of letting it contaminate the trend radar.
        if "region_limited" not in raw:
            return False
        if wanted_region and not bool(raw.get("region_limited")):
            return False
    return True


def _raw_momentum(signal: ResearchSignal) -> float | None:
    raw = _raw_payload(signal)
    if "momentum_percent" in raw:
        return _clamp(_safe_float(raw.get("momentum_percent")) / 100.0, -1.0, 2.0)
    if "momentum" in raw:
        value = _safe_float(raw.get("momentum"))
        if abs(value) > 3:
            value /= 100.0
        return _clamp(value, -1.0, 2.0)
    if "growth" in raw:
        return _clamp(_safe_float(raw.get("growth")) / 100.0, -1.0, 2.0)
    if "current" in raw and "baseline" in raw:
        current = _safe_float(raw.get("current"))
        baseline = max(1.0, _safe_float(raw.get("baseline"), 1.0))
        return _clamp((current - baseline) / baseline, -1.0, 2.0)
    kind = (signal.signal_type or "").lower()
    if kind == "rising_query":
        return 0.35
    if kind == "news_momentum":
        return 0.10
    if kind in {"community_momentum", "community_discovery", "short_video_discovery"}:
        return 0.05
    return None


def _series_momentum(rows: list[ResearchSignal]) -> list[float]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.source].append(row)
    samples: list[float] = []
    for source_rows in grouped.values():
        source_rows.sort(key=lambda x: x.observed_at)
        if len(source_rows) < 2:
            continue
        oldest = source_rows[0]
        newest = source_rows[-1]
        if (newest.observed_at - oldest.observed_at).total_seconds() < 3600:
            continue
        old_score = max(10.0, _safe_float(oldest.score))
        new_score = _safe_float(newest.score)
        samples.append(_clamp((new_score - old_score) / old_score, -1.0, 2.0))
    return samples


def _cluster_signals(rows: list[ResearchSignal]) -> list[list[ResearchSignal]]:
    ordered = sorted(
        rows,
        key=lambda x: (x.observed_at, _safe_float(x.score), _safe_float(x.confidence)),
        reverse=True,
    )
    clusters: list[dict] = []
    for row in ordered:
        canonical = _canonical_topic(row.topic)
        if not canonical:
            continue
        matched = None
        for cluster in clusters:
            if _same_cluster(canonical, cluster["canonical"]):
                matched = cluster
                break
        if matched is None:
            clusters.append({"canonical": canonical, "rows": [row]})
        else:
            matched["rows"].append(row)
            current = matched["canonical"]
            if len(canonical.split()) < len(current.split()):
                matched["canonical"] = canonical
    return [cluster["rows"] for cluster in clusters]


def _latest_by_source(rows: list[ResearchSignal]) -> list[ResearchSignal]:
    latest = {}
    for row in sorted(rows, key=lambda x: (x.observed_at, _safe_float(x.score)), reverse=True):
        latest.setdefault(row.source, row)
    return list(latest.values())


def _status(score: float, direction: str, confirmed: bool) -> str:
    if direction == "cooling" and score >= 25:
        return "COOLING"
    if score >= 80 and confirmed:
        return "BREAKOUT"
    if score >= 65 and confirmed:
        return "TRENDING"
    if direction == "rising" and score >= 45:
        return "RISING"
    if score >= 25:
        return "WATCH"
    return "NOT_TRENDING"


def _assess_cluster(rows: list[ResearchSignal], now: datetime) -> dict | None:
    latest = [row for row in _latest_by_source(rows) if _freshness(row, now) > 0]
    if not latest:
        return None

    latest.sort(
        key=lambda row: (
            _safe_float(row.score)
            * (0.55 + 0.45 * _clamp(_safe_float(row.confidence, 0.5), 0.0, 1.0))
            * _freshness(row, now)
        ),
        reverse=True,
    )
    representative = latest[0]
    source_count = len(latest)

    strengths = []
    confidences = []
    freshness_values = []
    for row in latest:
        confidence = _clamp(_safe_float(row.confidence, 0.5), 0.0, 1.0)
        fresh = _freshness(row, now)
        score = _clamp(_safe_float(row.score), 0.0, 100.0)
        strengths.append(score * (0.55 + 0.45 * confidence) * fresh)
        confidences.append(confidence)
        freshness_values.append(fresh)

    strength = sum(strengths) / max(1, len(strengths))
    confirmation_component = 30.0 if source_count == 1 else 75.0 if source_count == 2 else 100.0
    freshness_component = 100.0 * (sum(freshness_values) / max(1, len(freshness_values)))

    momentum_samples = _series_momentum(rows)
    for row in latest:
        value = _raw_momentum(row)
        if value is not None:
            momentum_samples.append(value)
    momentum = median(momentum_samples) if momentum_samples else 0.0
    momentum = _clamp(momentum, -1.0, 2.0)
    direction = "cooling" if momentum <= -0.20 else "rising" if momentum >= 0.15 else "stable"
    momentum_component = _clamp(50.0 + 50.0 * momentum, 0.0, 100.0)

    trend_score = _clamp(
        0.55 * strength
        + 0.20 * confirmation_component
        + 0.10 * freshness_component
        + 0.15 * momentum_component,
        0.0,
        100.0,
    )

    source_factor = 0.65 if source_count == 1 else 0.85 if source_count == 2 else 1.0
    # Cross-source confidence describes the quality and freshness of the current
    # evidence. Historical observations belong to momentum, so absence of
    # history must not penalize whether fresh independent sources corroborate.
    confidence = _clamp(
        (sum(confidences) / max(1, len(confidences)))
        * (sum(freshness_values) / max(1, len(freshness_values)))
        * source_factor,
        0.0,
        1.0,
    )
    rounded_confidence = round(confidence, 3)
    confirmed = source_count >= 2 and rounded_confidence >= 0.55

    # Show only the newest evidence from each independent source. Repeated
    # collection runs remain in signal_ids/history but do not duplicate the
    # user-facing evidence list.
    evidence_rows = sorted(
        latest,
        key=lambda x: (x.observed_at, _safe_float(x.score), _safe_float(x.confidence)),
        reverse=True,
    )[:8]

    return {
        "topic": representative.topic,
        "canonical_topic": _canonical_topic(representative.topic),
        "status": _status(trend_score, direction, confirmed),
        "direction": direction,
        "trend_score": round(trend_score, 2),
        "confidence": rounded_confidence,
        "confirmed": confirmed,
        "source_count": source_count,
        "sources": sorted({row.source for row in latest}),
        "momentum": round(momentum, 4),
        "region": representative.region,
        "latest_observed_at": _as_utc(max(row.observed_at for row in latest)),
        "signal_ids": sorted({row.id for row in rows if row.id is not None}),
        "evidence": [
            {
                "id": row.id,
                "source": row.source,
                "type": row.signal_type,
                "topic": row.topic,
                "summary": row.summary,
                "url": row.source_url,
                "score": row.score,
                "confidence": row.confidence,
                "observed_at": _as_utc(row.observed_at),
            }
            for row in evidence_rows
        ],
    }


def assess_trends(
    db: Session,
    profile_id: str,
    window_days: int = 30,
    region: str | None = None,
    limit: int = 50,
) -> dict:
    now = datetime.utcnow()
    since = now - timedelta(days=max(1, window_days))
    rows = db.scalars(
        select(ResearchSignal).where(
            ResearchSignal.profile_id == profile_id,
            ResearchSignal.observed_at >= since,
            ResearchSignal.signal_type.in_(TREND_SIGNAL_TYPES),
        )
    ).all()

    filtered = []
    wanted_region = str(region or "").strip().upper()
    for row in rows:
        if wanted_region and row.region and row.region.upper() != wanted_region:
            continue
        if not _evidence_usable(row, wanted_region):
            continue
        if _freshness(row, now) <= 0:
            continue
        filtered.append(row)

    items = []
    for cluster in _cluster_signals(filtered):
        assessed = _assess_cluster(cluster, now)
        if assessed is not None:
            items.append(assessed)

    rank = {
        "BREAKOUT": 5,
        "TRENDING": 4,
        "RISING": 3,
        "COOLING": 2,
        "WATCH": 1,
        "NOT_TRENDING": 0,
    }
    items.sort(
        key=lambda x: (rank.get(x["status"], 0), x["trend_score"], x["confidence"]),
        reverse=True,
    )

    return {
        "profile_id": profile_id,
        "generated_at": _as_utc(now),
        "window_days": window_days,
        "region": region,
        "items": items[: max(1, limit)],
    }
