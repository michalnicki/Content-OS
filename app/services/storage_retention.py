from __future__ import annotations
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, AssetEmbedding, AssetFingerprint, EditorialSlot, Post, PostAsset, Profile, ReviewOption, SlotAsset

ACTIVE_SLOT_STATES={
    "PLANNED","MEDIA_QUEUED","GENERATING","GENERATED","MEDIA_SELECTED",
    "QUALITY_READY","WAITING_FOR_HUMAN","COPY_PENDING"
}
ACTIVE_REVIEW_STATES={"READY","COPY_PENDING"}

def _root()->Path|None:
    raw=os.getenv("COMFYUI_OUTPUT_DIR","").strip()
    return Path(raw).resolve() if raw else None

def _safe_under_root(path:Path,root:Path)->bool:
    try:
        path.resolve().relative_to(root)
        return True
    except Exception:
        return False

def candidates(db:Session,retention_days:int|None=None,workspace_id:str|None=None)->list[dict]:
    days=max(1,int(retention_days or os.getenv("CONTENT_OS_GENERATED_RETENTION_DAYS","14") or "14"))
    cutoff=datetime.utcnow()-timedelta(days=days)
    root=_root()
    if not root or not root.exists():
        return []
    asset_stmt=select(Asset)
    if workspace_id:
        asset_stmt=asset_stmt.join(Profile,Profile.id==Asset.profile_id).where(Profile.workspace_id==workspace_id)
    generated=db.scalars(asset_stmt.where(
        Asset.source=="comfyui",
        Asset.created_at<cutoff
    ).order_by(Asset.created_at)).all()
    post_links=db.execute(
        select(PostAsset.asset_id,Post.status)
        .join(Post,Post.id==PostAsset.post_id)
    ).all()
    protected_posts=set()
    published_assets=set()
    for asset_id,status in post_links:
        if status in {"PUBLISHED","ANALYZED"}:
            published_assets.add(asset_id)
        else:
            protected_posts.add(asset_id)
    protected_review=set()
    options=db.scalars(select(ReviewOption).where(
        ReviewOption.status.in_(list(ACTIVE_REVIEW_STATES))
    )).all()
    for option in options:
        try:ids=json.loads(option.asset_ids_json or "[]")
        except Exception:ids=[]
        for aid in ids:
            try:protected_review.add(int(aid))
            except Exception:pass
    active_slot_assets=set(db.scalars(
        select(SlotAsset.asset_id).join(EditorialSlot,EditorialSlot.id==SlotAsset.slot_id).where(
            EditorialSlot.status.in_(list(ACTIVE_SLOT_STATES))
        )
    ).all())
    out=[]
    for asset in generated:
        if asset.id in protected_posts or asset.id in protected_review or asset.id in active_slot_assets:
            continue
        tags={}
        try: tags=json.loads(asset.tags or "{}")
        except Exception: tags={}
        archive=tags.get("archive") if isinstance(tags,dict) else {}
        drive=(archive or {}).get("google_drive") if isinstance(archive,dict) else {}
        drive_id=drive.get("id") if isinstance(drive,dict) else None
        archived_published=asset.id in published_assets and bool(drive_id)
        if asset.id in published_assets and not archived_published:
            continue
        path=Path(asset.path)
        if not _safe_under_root(path,root):
            continue
        size=path.stat().st_size if path.is_file() else 0
        out.append({
            "asset_id":asset.id,
            "path":str(path),
            "bytes":size,
            "created_at":asset.created_at.isoformat(),
            "action":"archive_local_evict" if archived_published else "delete_temp_asset",
            "drive_id":str(drive_id or ""),
        })
    return out

def cleanup(db:Session,dry_run:bool=True,retention_days:int|None=None,limit:int=500,workspace_id:str|None=None)->dict:
    rows=candidates(db,retention_days,workspace_id=workspace_id)[:max(1,min(limit,5000))]
    bytes_total=sum(int(x["bytes"]) for x in rows)
    if dry_run:
        return {
            "dry_run":True,
            "candidates":len(rows),
            "bytes":bytes_total,
            "gigabytes":round(bytes_total/(1024**3),3),
            "items":rows[:100],
        }
    deleted=[];errors=[]
    for item in rows:
        asset=db.get(Asset,item["asset_id"])
        if not asset:
            continue
        path=Path(item["path"])
        try:
            if path.is_file():
                path.unlink()
            # SlotAsset/embeddings/fingerprints cascade only where DB FKs are enforced;
            # explicitly remove slot links to keep SQLite installations clean.
            if item.get("action")=="archive_local_evict" and item.get("drive_id"):
                asset.source="google_drive_archive"
                asset.path="drive:"+str(item["drive_id"])
                db.add(asset)
            else:
                db.query(SlotAsset).filter(SlotAsset.asset_id==asset.id).delete(synchronize_session=False)
                db.query(AssetEmbedding).filter(AssetEmbedding.asset_id==asset.id).delete(synchronize_session=False)
                db.query(AssetFingerprint).filter(AssetFingerprint.asset_id==asset.id).delete(synchronize_session=False)
                db.delete(asset)
            db.commit()
            deleted.append(item)
        except Exception as exc:
            db.rollback()
            errors.append({"asset_id":item["asset_id"],"error":str(exc)})
    return {
        "dry_run":False,
        "deleted":len(deleted),
        "bytes":sum(int(x["bytes"]) for x in deleted),
        "gigabytes":round(sum(int(x["bytes"]) for x in deleted)/(1024**3),3),
        "errors":errors,
    }
