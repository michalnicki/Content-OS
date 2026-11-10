from __future__ import annotations
import json
import re
import unicodedata
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, EditorialSlot, ReviewOption, SlotAsset
from . import ai_quality, video_intelligence, generative_qa, library_indexer

def _norm(v:str)->str:
    v=unicodedata.normalize("NFKD",(v or "").casefold())
    return "".join(ch for ch in v if not unicodedata.combining(ch))

def _tokens(v:str)->set[str]:
    return {x for x in re.findall(r"[a-z0-9_]+",_norm(v)) if len(x)>=3}

def _vision(asset:Asset)->dict:
    try:
        data=json.loads(asset.tags or "{}")
    except Exception:
        data={}
    if not isinstance(data,dict):
        return {}
    v=data.get("vision")
    return v if isinstance(v,dict) else {}

def _relevance(slot:EditorialSlot,asset:Asset)->float:
    q=_tokens(slot.theme+" "+slot.media_query)
    v=_vision(asset)
    m=_tokens(str(v.get("subject") or "")+" "+" ".join(str(x) for x in (v.get("tags") or [])))
    if not q:
        return 0.5
    overlap=len(q&m)
    return min(1.0,(overlap/max(1,len(q)))*0.75+(0.25 if overlap else 0.0))

def _ensure_quality(db:Session,slot:EditorialSlot,row:SlotAsset,profile_description:str)->tuple[float,float,dict]:
    asset=db.get(Asset,row.asset_id)
    if not asset or asset.profile_id!=slot.profile_id:
        raise RuntimeError(f"Brak assetu {row.asset_id}")
    from ..models import ContentSession
    session=db.get(ContentSession,slot.session_id)
    if session and session.kind=="content_run":
        ai_quality.resolve_image(asset)
        if asset.source=="comfyui" and not generative_qa.available():
            raise RuntimeError("Generated-media QA model is unavailable")
    detail={}
    if asset.ai_score is None or not _vision(asset) or (asset.source=="comfyui" and _vision(asset).get("publishability_score") is None):
        if asset.media_type=="video":
            result=video_intelligence.assess(asset,profile_description)
        else:
            result=ai_quality.assess(asset,profile_description,use_vision=True)
        asset.tags=ai_quality.merge_quality_tags(asset,result)
        asset.ai_score=result["overall_score"]
        asset.status="AI_REVIEWED"
        library_indexer.mark_done(asset)
        db.add(asset)
        detail["quality_generated"]=True
    relevance=_relevance(slot,asset)
    quality=max(0.0,min(100.0,float(asset.ai_score or 0)))
    final=round(0.58*(quality/100.0)+0.42*relevance,4)
    vision=_vision(asset)
    issue_count=len(vision.get("issues") or []) if isinstance(vision,dict) else 0
    final=max(0.0,final-min(0.25,0.04*issue_count))
    generated_qa=None
    if asset.source=="comfyui" and generative_qa.available():
        generated_qa=generative_qa.assess_generated(asset,profile_description)
        if generated_qa.get("hard_reject"):
            final=0.0
        else:
            gen_score=max(0.0,min(1.0,float(generated_qa.get("score") or 0)/100.0))
            final=round(0.44*(quality/100.0)+0.31*relevance+0.25*gen_score,4)
    detail.update({
        "subject":vision.get("subject","") if isinstance(vision,dict) else "",
        "tags":vision.get("tags",[]) if isinstance(vision,dict) else [],
        "issues":vision.get("issues",[]) if isinstance(vision,dict) else [],
        "generative_qa":generated_qa,
        "hard_reject":bool(generated_qa and generated_qa.get("hard_reject")),
        "final":round(final,4),
    })
    return relevance,quality,detail

def _bundles(ranked:list[SlotAsset],fmt:str)->list[list[SlotAsset]]:
    if not ranked:
        return []
    if fmt!="carousel":
        return [[x] for x in ranked[:3]]
    size=min(5,len(ranked))
    bundles=[]
    for start in (0,1,2):
        seq=[]
        ids=set()
        for offset in range(len(ranked)):
            row=ranked[(start+offset)%len(ranked)]
            if row.asset_id in ids:
                continue
            seq.append(row);ids.add(row.asset_id)
            if len(seq)>=size:
                break
        signature=[x.asset_id for x in seq]
        if seq and signature not in [[y.asset_id for y in b] for b in bundles]:
            bundles.append(seq)
        if len(bundles)>=3:
            break
    return bundles

def build_review_candidates(db:Session,slot:EditorialSlot,profile_description:str)->dict:
    from ..models import ContentSession
    session=db.get(ContentSession,slot.session_id)
    if session and session.kind=="content_run":
        existing=db.scalars(select(ReviewOption).where(ReviewOption.slot_id==slot.id)).all()
        if existing:
            if slot.status not in {"WAITING_FOR_HUMAN","APPROVED","SCHEDULED","PUBLISHED"}:
                slot.status="QUALITY_READY";db.commit()
            return {"slot_id":slot.id,"options":len(existing),"option_ids":[o.id for o in existing],"resumed":True}
    rows=db.scalars(select(SlotAsset).where(SlotAsset.slot_id==slot.id).order_by(
        SlotAsset.final_score.desc().nullslast(),SlotAsset.rank.asc().nullslast(),SlotAsset.id
    )).all()
    if not rows:
        raise RuntimeError("Slot nie ma kandydatów media")
    errors=[]
    for row in rows:
        try:
            rel,quality,detail=_ensure_quality(db,slot,row,profile_description)
            row.relevance_score=rel
            row.quality_score=quality
            row.final_score=detail["final"]
            row.detail_json=json.dumps(detail,ensure_ascii=False)
            row.status="QA_REJECTED" if detail.get("hard_reject") else "AI_REVIEWED"
            db.add(row);db.commit()
        except Exception as exc:
            db.rollback()
            current=db.get(SlotAsset,row.id)
            if current:
                current.status="QA_ERROR"
                current.detail_json=json.dumps({"error":str(exc)},ensure_ascii=False)
                db.commit()
            errors.append({"slot_asset_id":row.id,"error":str(exc),"retryable":not isinstance(exc,(ValueError,FileNotFoundError))})
    ranked=db.scalars(select(SlotAsset).where(
        SlotAsset.slot_id==slot.id,SlotAsset.status=="AI_REVIEWED"
    ).order_by(SlotAsset.final_score.desc(),SlotAsset.quality_score.desc())).all()
    for idx,row in enumerate(ranked,start=1):
        row.rank=idx
    db.commit()
    qualified=[x for x in ranked if (x.quality_score or 0)>=55 and (x.final_score or 0)>=0.42]
    if session and session.kind=="content_run":
        qualified=[x for x in qualified if (x.relevance_score or 0)>0 and _vision(db.get(Asset,x.asset_id))]
    bundles=_bundles(qualified,slot.format)
    db.query(ReviewOption).filter(
        ReviewOption.slot_id==slot.id,
        ReviewOption.status.in_(["READY","COPY_PENDING"])
    ).delete(synchronize_session=False)
    options=[]
    for i,bundle in enumerate(bundles[:3],start=1):
        score=round(sum(float(x.final_score or 0) for x in bundle)/len(bundle),4)
        option=ReviewOption(
            slot_id=slot.id,profile_id=slot.profile_id,option_no=i,status="COPY_PENDING",
            asset_ids_json=json.dumps([x.asset_id for x in bundle]),
            rationale=f"AI Quality rank {i}; {len(bundle)} asset(s); theme={slot.theme}",
            score=score,
        )
        db.add(option);db.flush();options.append(option)
    slot.status="QUALITY_READY" if options else "QUALITY_GAP"
    db.commit()
    return {
        "slot_id":slot.id,
        "qualified":len(qualified),
        "options":len(options),
        "option_ids":[x.id for x in options],
        "errors":errors,
    }
