from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Asset, EditorialSlot, Post, PostAsset, ReviewFeedback, ReviewOption
)

def list_review_groups(db:Session,profile_id:str,limit:int=50)->list[dict]:
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.status=="WAITING_FOR_HUMAN"
    ).order_by(EditorialSlot.scheduled_for).limit(limit)).all()
    groups=[]
    for slot in slots:
        options=db.scalars(select(ReviewOption).where(
            ReviewOption.slot_id==slot.id,
            ReviewOption.status=="READY"
        ).order_by(ReviewOption.option_no)).all()
        if not options:
            continue
        out=[]
        for option in options:
            ids=json.loads(option.asset_ids_json or "[]")
            assets=[]
            for aid in ids:
                asset=db.get(Asset,aid)
                if asset:
                    assets.append({
                        "id":asset.id,"filename":asset.filename,"media_type":asset.media_type,
                        "preview_url":f"/api/assets/{asset.id}/preview","quality_score":asset.ai_score
                    })
            out.append({
                "id":option.id,"option_no":option.option_no,"caption":option.caption,
                "rationale":option.rationale,"score":option.score,"assets":assets
            })
        groups.append({
            "slot_id":slot.id,"scheduled_for":slot.scheduled_for,"theme":slot.theme,
            "format":slot.format,"platform":slot.platform,"objective":slot.objective,
            "rationale":slot.rationale,"options":out
        })
    return groups

def approve_option(db:Session,option_id:int)->dict:
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    ids=json.loads(option.asset_ids_json or "[]")
    post=Post(
        profile_id=slot.profile_id,
        title=slot.theme[:250],
        format=slot.format,
        category=slot.theme[:64],
        caption=option.caption,
        platforms=json.dumps([slot.platform],ensure_ascii=False),
        status="SCHEDULED",
        publish_at=slot.scheduled_for,
    )
    db.add(post);db.flush()
    for pos,aid in enumerate(ids):
        asset=db.get(Asset,aid)
        if asset and asset.profile_id==slot.profile_id:
            db.add(PostAsset(post_id=post.id,asset_id=aid,position=pos))
    siblings=db.scalars(select(ReviewOption).where(ReviewOption.slot_id==slot.id)).all()
    for sibling in siblings:
        sibling.status="APPROVED" if sibling.id==option.id else "REJECTED"
        db.add(sibling)
    slot.status="SCHEDULED"
    slot.post_id=post.id
    db.add(slot)
    db.add(ReviewFeedback(profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,action="APPROVE"))
    db.commit()
    return {"slot_id":slot.id,"option_id":option.id,"post_id":post.id,"status":"SCHEDULED"}

def reject_option(db:Session,option_id:int,note:str="")->dict:
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    option.status="REJECTED"
    db.add(option)
    db.add(ReviewFeedback(profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,action="REJECT",note=note[:2000]))
    db.flush()
    remaining=db.scalar(select(ReviewOption.id).where(
        ReviewOption.slot_id==slot.id,ReviewOption.status=="READY"
    ))
    if not remaining:
        slot.status="REVIEW_REJECTED"
        db.add(slot)
    db.commit()
    return {"slot_id":slot.id,"option_id":option.id,"status":option.status}

def feedback_action(db:Session,option_id:int,action:str,note:str="")->dict:
    allowed={"MORE_LIKE_THIS","MODIFY"}
    if action not in allowed:
        raise ValueError("Unsupported feedback action")
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    db.add(ReviewFeedback(profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,action=action,note=note[:2000]))
    db.commit()
    return {"slot_id":slot.id,"option_id":option.id,"action":action}


def modify_option(db:Session,option_id:int,caption:str,note:str="")->dict:
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    if option.status!="READY":
        raise RuntimeError("Only READY review options can be edited")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    new_caption=str(caption or "").strip()
    if not new_caption:
        raise ValueError("Caption cannot be empty")
    option.caption=new_caption
    db.add(option)
    db.add(ReviewFeedback(
        profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,
        action="MODIFY",note=(note.strip() or "Manual copy edit")[:2000]
    ))
    db.commit()
    return {
        "slot_id":slot.id,
        "option_id":option.id,
        "status":option.status,
        "caption":option.caption,
    }
