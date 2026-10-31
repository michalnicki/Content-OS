from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, AssetFingerprint, Profile
from . import ai_quality, embedding_service, fingerprint_service, video_intelligence

def _needs_vision(asset:Asset)->bool:
    try:
        data=json.loads(asset.tags or "{}")
    except Exception:
        return True
    return not (isinstance(data,dict) and isinstance(data.get("vision"),dict))

def process_batch(db:Session,profile_id:str,limit:int=16)->dict:
    profile=db.get(Profile,profile_id)
    assets=db.scalars(select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"])
    ).order_by(Asset.ai_score.is_not(None),Asset.id).limit(1000)).all()
    pending=[a for a in assets if a.ai_score is None or _needs_vision(a)][:limit]
    done=[];errors=[]
    for asset in pending:
        try:
            if asset.media_type=="video":
                result=video_intelligence.assess(asset,profile.description if profile else "")
            else:
                result=ai_quality.assess(asset,profile.description if profile else "",use_vision=True)
            asset.tags=ai_quality.merge_quality_tags(asset,result)
            asset.ai_score=result["overall_score"]
            asset.status="AI_REVIEWED"
            db.add(asset);db.commit()
            try:
                fingerprint_service.ensure(db,asset)
            except Exception:
                pass
            done.append(asset.id)
        except Exception as exc:
            db.rollback();errors.append({"asset_id":asset.id,"error":str(exc)})
    fingerprinted=0
    fingerprint_candidates=db.scalars(select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"]),
        Asset.ai_score.is_not(None)
    ).order_by(Asset.id).limit(5000)).all()
    for asset in fingerprint_candidates:
        if fingerprinted>=limit:
            break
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
    remaining=0
    check=db.scalars(select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"])
    ).order_by(Asset.id).limit(5000)).all()
    for asset in check:
        if asset.ai_score is None or _needs_vision(asset):
            remaining+=1
    return {
        "profile_id":profile_id,"processed":len(done),"asset_ids":done,
        "errors":errors,"remaining_estimate":remaining,"embedding":embedding,"fingerprinted":fingerprinted,
    }
