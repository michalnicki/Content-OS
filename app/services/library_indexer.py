from __future__ import annotations
import json
from datetime import datetime, timedelta
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Asset, AssetFingerprint, Profile
from . import ai_quality, embedding_service, fingerprint_service, video_intelligence, visual_intelligence

PENDING={"PENDING","RETRY"}
ACTIVE={"INDEXING"}
DONE={"DONE"}
FAILED={"ERROR"}


def _needs_vision(asset:Asset)->bool:
    try:
        data=json.loads(asset.tags or "{}")
    except Exception:
        return True
    return not (isinstance(data,dict) and isinstance(data.get("vision"),dict))


def mark_done(asset:Asset)->None:
    asset.index_status="DONE"
    asset.index_error=""
    asset.index_not_before=None
    asset.indexed_at=datetime.utcnow()


def enqueue_asset(asset:Asset,force:bool=False)->bool:
    if asset.media_type not in {"image","video"}:
        return False
    if not force and asset.index_status=="DONE" and asset.ai_score is not None and not _needs_vision(asset):
        return False
    asset.index_status="PENDING"
    asset.index_error=""
    asset.index_not_before=None
    if force:
        asset.index_attempts=0
        asset.indexed_at=None
    return True


def enqueue_assets(db:Session,profile_id:str,asset_ids:list[int]|None=None,force:bool=False)->dict:
    stmt=select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"])
    )
    if asset_ids:
        stmt=stmt.where(Asset.id.in_(asset_ids))
    rows=db.scalars(stmt.order_by(Asset.id)).all()
    queued=skipped=0
    for asset in rows:
        if enqueue_asset(asset,force=force):
            queued+=1
        else:
            skipped+=1
    db.commit()
    return {"profile_id":profile_id,"queued":queued,"skipped":skipped}


def recover(db:Session)->int:
    rows=db.scalars(select(Asset).where(Asset.index_status=="INDEXING")).all()
    for asset in rows:
        asset.index_status="RETRY"
        asset.index_error="Indexing interrupted by application restart"
        asset.index_not_before=None
    if rows:
        db.commit()
    return len(rows)


def progress(db:Session,profile_id:str)->dict:
    rows=db.execute(
        select(Asset.index_status,func.count(Asset.id))
        .where(Asset.profile_id==profile_id,Asset.media_type.in_(["image","video"]))
        .group_by(Asset.index_status)
    ).all()
    counts={str(status or "PENDING"):int(count) for status,count in rows}
    total=sum(counts.values())
    done=counts.get("DONE",0)
    pending=sum(counts.get(x,0) for x in PENDING)
    indexing=sum(counts.get(x,0) for x in ACTIVE)
    failed=sum(counts.get(x,0) for x in FAILED)
    return {
        "profile_id":profile_id,
        "total":total,
        "done":done,
        "pending":pending,
        "indexing":indexing,
        "failed":failed,
        "remaining":pending+indexing,
        "percent":round((done/total)*100,1) if total else 100.0,
    }


def process_batch(db:Session,profile_id:str,limit:int=16)->dict:
    profile=db.get(Profile,profile_id)
    if not profile:
        return {"profile_id":profile_id,"processed":0,"asset_ids":[],"errors":[{"error":"Profile not found"}],"remaining_estimate":0}
    now=datetime.utcnow()
    pending=db.scalars(select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"]),
        Asset.index_status.in_(tuple(PENDING)),
        or_(Asset.index_not_before.is_(None),Asset.index_not_before<=now),
    ).order_by(Asset.index_not_before.is_not(None),Asset.id).limit(max(1,limit))).all()

    done=[];errors=[]
    for asset in pending:
        if asset.ai_score is not None and not _needs_vision(asset) and (asset.media_type!='image' or visual_intelligence.has_current_or_legacy(db,asset,profile.description or '')):
            mark_done(asset)
            db.commit()
            done.append(asset.id)
            continue
        asset.index_status="INDEXING"
        asset.index_error=""
        db.commit()
        try:
            if asset.media_type=="video":
                result=video_intelligence.assess(asset,profile.description or "")
            else:
                result=visual_intelligence.assess(db,asset,profile.description or "",use_vision=True)
            asset.tags=ai_quality.merge_quality_tags(asset,result)
            asset.ai_score=result["overall_score"]
            asset.status="AI_REVIEWED"
            mark_done(asset)
            asset.index_attempts=int(asset.index_attempts or 0)+1
            db.add(asset);db.commit()
            try:
                fingerprint_service.ensure(db,asset)
            except Exception:
                pass
            done.append(asset.id)
        except Exception as exc:
            db.rollback()
            current=db.get(Asset,asset.id)
            if not current:
                continue
            attempts=int(current.index_attempts or 0)+1
            current.index_attempts=attempts
            current.index_error=str(exc)
            if attempts>=3:
                current.index_status="ERROR"
                current.index_not_before=None
            else:
                current.index_status="RETRY"
                current.index_not_before=datetime.utcnow()+timedelta(seconds=min(300,30*(2**(attempts-1))))
            db.commit()
            errors.append({"asset_id":asset.id,"error":str(exc),"attempts":attempts,"status":current.index_status})

    fingerprinted=0
    if done:
        fingerprint_candidates=db.scalars(select(Asset).where(
            Asset.profile_id==profile_id,
            Asset.id.in_(done)
        ).order_by(Asset.id)).all()
        for asset in fingerprint_candidates:
            if db.get(AssetFingerprint,asset.id):
                continue
            try:
                fingerprint_service.ensure(db,asset)
                fingerprinted+=1
            except Exception:
                pass

    embedding={"available":embedding_service.available(),"indexed":0}
    if done and embedding_service.available():
        try:
            embedding=embedding_service.index_assets(db,profile_id,limit=max(limit*2,32),force=False)
        except Exception as exc:
            embedding={"available":True,"indexed":0,"error":str(exc)}

    state=progress(db,profile_id)
    return {
        "profile_id":profile_id,
        "processed":len(done),
        "asset_ids":done,
        "errors":errors,
        "remaining_estimate":state["remaining"],
        "progress":state,
        "embedding":embedding,
        "fingerprinted":fingerprinted,
    }
