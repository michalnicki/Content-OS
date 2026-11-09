from __future__ import annotations
import json
import re
import unicodedata
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, AssetFingerprint, EditorialSlot, Post, PostAsset
from . import embedding_service, fingerprint_service

def _norm(v: str) -> str:
    v = unicodedata.normalize("NFKD", (v or "").casefold())
    return "".join(ch for ch in v if not unicodedata.combining(ch))

def _tokens(v: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9_]+", _norm(v)) if len(x) >= 3}

def _metadata(asset: Asset) -> dict:
    try:
        data = json.loads(asset.tags or "{}")
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    vision = data.get("vision") if isinstance(data.get("vision"), dict) else {}
    return {
        "subject": str(vision.get("subject") or ""),
        "tags": [str(x) for x in (vision.get("tags") or [])],
        "issues": [str(x) for x in (vision.get("issues") or [])],
        "suggested_formats": [str(x) for x in (vision.get("suggested_formats") or [])],
    }

def _recently_used_asset_ids(db: Session, profile_id: str, days: int = 60) -> dict[int, int]:
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.execute(
        select(PostAsset.asset_id, Post.published_at, Post.created_at)
        .join(Post, Post.id == PostAsset.post_id)
        .where(
            Post.profile_id == profile_id,
            ((Post.published_at.is_not(None)) & (Post.published_at >= since)) | (Post.created_at >= since),
        )
    ).all()
    counts: dict[int, int] = {}
    for aid, _, _ in rows:
        counts[aid] = counts.get(aid, 0) + 1
    return counts

def rank_assets(db: Session, slot: EditorialSlot, candidate_limit: int = 80, excluded_ids: set[int] | None = None) -> list[dict]:
    query_tokens = _tokens(slot.media_query + " " + slot.theme)
    used = _recently_used_asset_ids(db, slot.profile_id)
    desired_media_type="video" if slot.format=="reel" else "image"
    assets = db.scalars(
        select(Asset).where(
            Asset.profile_id == slot.profile_id,
            Asset.id.notin_(excluded_ids or set()),
            Asset.media_type == desired_media_type,
            Asset.ai_score.is_not(None),
        ).order_by(Asset.ai_score.desc()).limit(1000)
    ).all()
    semantic={}
    try:
        semantic=embedding_service.semantic_scores(
            db,slot.profile_id,slot.media_query+" "+slot.theme,[x.id for x in assets]
        )
    except Exception:
        semantic={}
    fingerprints={}
    if assets:
        fingerprints={
            row.asset_id:row.hash_hex
            for row in db.scalars(select(AssetFingerprint).where(
                AssetFingerprint.profile_id==slot.profile_id,
                AssetFingerprint.asset_id.in_([x.id for x in assets])
            )).all()
        }
    ranked = []
    for asset in assets:
        meta = _metadata(asset)
        text_tokens = _tokens(meta["subject"] + " " + " ".join(meta["tags"]))
        if query_tokens:
            overlap = len(query_tokens & text_tokens)
            coverage = overlap / max(1, len(query_tokens))
            related = 1.0 if overlap else 0.0
        else:
            coverage = 0.25
            related = 0.25
        format_bonus = 0.08 if slot.format in meta["suggested_formats"] else 0.0
        quality = max(0.0, min(1.0, float(asset.ai_score or 0) / 100.0))
        issue_penalty = min(0.25, 0.04 * len(meta["issues"]))
        reuse_penalty = min(0.45, 0.15 * used.get(asset.id, 0))
        keyword_relevance = min(1.0, 0.70 * coverage + 0.30 * related)
        semantic_relevance = semantic.get(asset.id)
        relevance = (
            0.72 * semantic_relevance + 0.28 * keyword_relevance
            if semantic_relevance is not None else keyword_relevance
        )
        total = 0.55 * relevance + 0.38 * quality + format_bonus - issue_penalty - reuse_penalty
        if query_tokens and not (query_tokens & text_tokens):
            total -= 0.20
        ranked.append({
            "asset_id": asset.id,
            "filename": asset.filename,
            "subject": meta["subject"],
            "tags": meta["tags"],
            "quality_score": asset.ai_score,
            "keyword_relevance": round(keyword_relevance, 4),
            "semantic_relevance": semantic_relevance,
            "relevance": round(relevance, 4),
            "reuse_count_60d": used.get(asset.id, 0),
            "fingerprint": fingerprints.get(asset.id),
            "score": round(total, 4),
            "preview_url": f"/api/assets/{asset.id}/preview",
        })
    ranked.sort(key=lambda x: (-x["score"], -(x["quality_score"] or 0), x["asset_id"]))
    return ranked[:candidate_limit]

def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

def select_diverse(candidates: list[dict], count: int = 3, similarity_threshold: float = 0.72) -> list[dict]:
    chosen = []
    chosen_tokens = []
    chosen_hashes = []
    for item in candidates:
        tok = _tokens(item.get("subject", "") + " " + " ".join(item.get("tags") or []))
        h=item.get("fingerprint")
        text_duplicate=any(_jaccard(tok, other) >= similarity_threshold for other in chosen_tokens)
        visual_duplicate=bool(h and any(fingerprint_service.distance_hex(h,other)<=8 for other in chosen_hashes if other))
        if text_duplicate or visual_duplicate:
            continue
        chosen.append(item)
        chosen_tokens.append(tok)
        chosen_hashes.append(h)
        if len(chosen) >= count:
            break
    if len(chosen) < count:
        existing = {x["asset_id"] for x in chosen}
        for item in candidates:
            if item["asset_id"] not in existing:
                chosen.append(item)
                if len(chosen) >= count:
                    break
    return chosen

def select_for_slot(db: Session, slot: EditorialSlot, count: int | None = None, excluded_ids: set[int] | None = None) -> dict:
    desired = count or (5 if slot.format == "carousel" else 1)
    candidates = rank_assets(db, slot, excluded_ids=excluded_ids)
    selected = select_diverse(candidates, desired)
    coverage = "good" if len(selected) >= desired and selected and selected[0]["score"] >= 0.45 else "weak"
    return {
        "slot_id": slot.id,
        "theme": slot.theme,
        "format": slot.format,
        "desired": desired,
        "coverage": coverage,
        "selected": selected,
        "candidates": candidates[:max(12, desired * 3)],
        "candidates_considered": len(candidates),
        "note": "AI Vision metadata + semantic relevance when available + quality + recent-use penalty + diversity.",
    }
