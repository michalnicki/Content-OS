"""Read-only cursor-based import of accessible Facebook Page post history.

Each batch is explicitly requested, making it resumable without persisting Graph
user tokens/cursors. No external publishing and no legacy Meta credentials.
"""
from __future__ import annotations

import json
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PerformanceSnapshot
from .account_config import provider_connection_account
from .time_utils import parse_external_to_utc_naive
from . import meta_api

POST_FIELDS = (
    "id,message,created_time,permalink_url,full_picture,shares,"
    "comments.limit(0).summary(true),reactions.limit(0).summary(true)"
)
BASIC_POST_FIELDS = "id,message,created_time,permalink_url"


def _selected_page(profile_id: str) -> tuple[str, str]:
    runtime = provider_connection_account(profile_id, "meta", required_capability="analytics")
    page_id = str(runtime.get("page_id") or "")
    token = str(runtime.get("access_token") or "")
    if not page_id or not token:
        raise ValueError("Brak wybranej strony Facebook z uprawnieniem do analityki.")
    return page_id, token


def readiness(profile_id: str) -> dict:
    try:
        page_id, _ = _selected_page(profile_id)
    except ValueError as exc:
        return {"ready": False, "reason": str(exc), "page_id": ""}
    return {"ready": True, "reason": "", "page_id": page_id}


def _count(item: dict, field: str) -> int | None:
    data = item.get(field)
    if not isinstance(data, dict):
        return None
    if field == "shares":
        value = data.get("count")
    else:
        value = (data.get("summary") or {}).get("total_count")
    return int(value) if isinstance(value, (int, float)) else None


def sync_page(db: Session, profile_id: str, *, after: str = "", limit: int = 100) -> dict:
    page_id, token = _selected_page(profile_id)
    params = {
        "fields": POST_FIELDS,
        "limit": max(1, min(int(limit), 100)),
        "access_token": token,
    }
    if after:
        params["after"] = after

    degraded_fields = False
    try:
        response = httpx.get(f"{meta_api.base()}/{page_id}/posts", params=params, timeout=45)
        payload = response.json()
        if response.status_code == 400:
            # Some Page/token combinations reject one of the engagement/media fields.
            # Preserve history import with the minimal stable post fields instead of
            # failing the entire analytics backfill.
            fallback_params = dict(params)
            fallback_params["fields"] = BASIC_POST_FIELDS
            response = httpx.get(f"{meta_api.base()}/{page_id}/posts", params=fallback_params, timeout=45)
            payload = response.json()
            degraded_fields = response.is_success
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("Nie udało się pobrać historii strony z Meta.") from exc
    if not response.is_success or not isinstance(payload, dict):
        error = payload.get("error") if isinstance(payload, dict) else {}
        message = str(error.get("message") or "").replace(token, "[REDACTED]") if isinstance(error, dict) else ""
        code = error.get("code") if isinstance(error, dict) else None
        detail = (message[:240] + (f" [code {code}]" if code is not None else "")) if message else f"HTTP {response.status_code}"
        raise RuntimeError(f"Meta odmówiło odczytu historii: {detail}.")

    new_count = 0
    updated_count = 0
    captured = datetime.utcnow()
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        external_id = str(item.get("id") or "")
        if not external_id:
            continue
        published = None
        if item.get("created_time"):
            try:
                published = parse_external_to_utc_naive(str(item["created_time"]))
            except (ValueError, TypeError):
                pass
        message = str(item.get("message") or "")
        # Idempotent re-sync: update newest snapshot instead of adding duplicates.
        existing = db.scalar(select(PerformanceSnapshot).where(
            PerformanceSnapshot.profile_id == profile_id,
            PerformanceSnapshot.platform == "facebook",
            PerformanceSnapshot.external_content_id == external_id,
        ).order_by(PerformanceSnapshot.captured_at.desc(), PerformanceSnapshot.id.desc()))
        if existing is None:
            existing = PerformanceSnapshot(
                profile_id=profile_id, platform="facebook", external_content_id=external_id,
            )
            db.add(existing)
            new_count += 1
        else:
            updated_count += 1
        existing.theme = message.split("\n", 1)[0][:120] or "Post Facebook"
        existing.format = "post"
        existing.published_at = published
        existing.likes = _count(item, "reactions")
        existing.comments = _count(item, "comments")
        existing.shares = _count(item, "shares")
        existing.captured_at = captured
        existing.raw_json = json.dumps({
            "source": "facebook_page_posts",
            "page_id": page_id,
            "post": item,
            "collected_at": captured.isoformat(),
        }, ensure_ascii=False)
    db.commit()
    paging = payload.get("paging") or {}
    next_cursor = str((paging.get("cursors") or {}).get("after") or "") if paging.get("next") else ""
    if next_cursor == after:
        next_cursor = ""
    return {
        "profile_id": profile_id,
        "page_id": page_id,
        "received": len(payload.get("data") or []),
        "created": new_count, "updated": updated_count,
        "next_cursor": next_cursor,
        "has_more": bool(next_cursor),
        "captured_at": captured.isoformat(),
        "degraded_fields": degraded_fields,
    }


def imported_posts(db: Session, profile_id: str, *, since: datetime | None = None,
                   until: datetime | None = None, limit: int = 1000) -> list[dict]:
    query = select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id == profile_id,
        PerformanceSnapshot.platform == "facebook",
    )
    if since:
        query = query.where(PerformanceSnapshot.published_at >= since)
    if until:
        query = query.where(PerformanceSnapshot.published_at < until)
    rows = db.scalars(query.order_by(
        PerformanceSnapshot.published_at.desc(),
        PerformanceSnapshot.captured_at.desc(),
    ).limit(max(1, min(limit, 10000)))).all()
    output = []
    seen = set()
    for row in rows:
        if row.external_content_id in seen:
            continue
        seen.add(row.external_content_id)
        try:
            raw = json.loads(row.raw_json or "{}")
        except (ValueError, TypeError):
            raw = {}
        post = raw.get("post") or {}
        output.append({
            "id": row.id, "external_id": row.external_content_id,
            "caption": str(post.get("message") or ""),
            "permalink": str(post.get("permalink_url") or ""),
            "image_url": str(post.get("full_picture") or ""),
            "published_at": row.published_at,
            "likes": row.likes, "comments": row.comments,
            "shares": row.shares, "views": row.views, "reach": row.reach,
            "captured_at": row.captured_at,
        })
    return output
