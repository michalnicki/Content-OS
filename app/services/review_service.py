from __future__ import annotations
import json
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import (
    Asset, EditorialSlot, Post, PostAsset, ProfilePolicy, ReviewFeedback, ReviewOption
)
from . import copy_agent, job_queue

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
            "format":slot.format,"content_tier":slot.content_tier,"platform":slot.platform,"objective":slot.objective,
            "rationale":slot.rationale,"options":out
        })
    return groups

def regenerate_copy(db:Session,option_id:int)->dict:
    source=db.get(ReviewOption,option_id)
    if not source:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,source.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    if source.status!="READY":
        raise ValueError("Tylko gotowe opcje Review mogą dostać nowy wariant copy")
    if slot.post_id:
        raise ValueError("Ta treść została już zatwierdzona. Zduplikuj post, aby tworzyć nowe copy.")
    sibling_count=db.scalar(select(func.count(ReviewOption.id)).where(ReviewOption.slot_id==slot.id)) or 0
    if sibling_count>=12:
        raise ValueError("Ten element Review ma już maksymalną liczbę wariantów copy")
    next_no=(db.scalar(select(func.max(ReviewOption.option_no)).where(ReviewOption.slot_id==slot.id)) or 0)+1
    option=ReviewOption(
        slot_id=slot.id,
        profile_id=slot.profile_id,
        option_no=next_no,
        status="COPY_PENDING",
        asset_ids_json=source.asset_ids_json,
        caption="",
        rationale=(source.rationale+" | Nowy wariant copy dla tej samej kreacji").strip(" |"),
        score=source.score,
    )
    db.add(option)
    db.flush()
    db.add(ReviewFeedback(
        profile_id=slot.profile_id,slot_id=slot.id,option_id=source.id,
        action="REGENERATE_COPY",note=f"Requested copy variant #{next_no}",
    ))
    db.commit()
    try:
        result=copy_agent.write_slot_copy(db,slot)
    except Exception:
        db.rollback()
        current=db.get(ReviewOption,option.id)
        if current:
            db.delete(current)
            db.commit()
        raise
    db.refresh(option)
    return {
        "slot_id":slot.id,
        "source_option_id":source.id,
        "option_id":option.id,
        "option_no":option.option_no,
        "caption":option.caption,
        "status":option.status,
        "copy":result,
    }


def approve_option(db:Session,option_id:int)->dict:
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    if slot.post_id:
        return {"slot_id": slot.id, "option_id": option.id, "post_id": slot.post_id, "status": slot.status}
    if option.status != "READY":
        raise ValueError("Only READY options can be approved")
    claim = db.execute(update(EditorialSlot).where(
        EditorialSlot.id == slot.id, EditorialSlot.post_id.is_(None),
        EditorialSlot.status == "WAITING_FOR_HUMAN",
    ).values(status="APPROVING"), execution_options={"synchronize_session": False})
    if claim.rowcount != 1:
        db.rollback()
        raise ValueError("Review changed in another request; refresh before approving")
    ids=json.loads(option.asset_ids_json or "[]")
    post=Post(
        profile_id=slot.profile_id,
        campaign_id=slot.campaign_id,
        title=slot.theme[:250],
        format=slot.format,
        category=slot.theme[:64],
        content_tier=slot.content_tier,
        caption=option.caption,
        platforms=json.dumps([slot.platform],ensure_ascii=False),
        status="APPROVED", review_state="APPROVED",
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
    slot.status="APPROVED"
    slot.post_id=post.id
    db.add(slot)
    db.add(ReviewFeedback(profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,action="APPROVE"))
    db.commit()
    from . import distribution_service
    if distribution_service.facebook(post):
        distribution_service.schedule(db, post)
    else:
        post.status = slot.status = "SCHEDULED"
        db.commit()
    return {"slot_id":slot.id,"option_id":option.id,"post_id":post.id,"status":post.status}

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

def _source_visuals(db:Session,option:ReviewOption)->list[dict]:
    try: ids=[int(x) for x in json.loads(option.asset_ids_json or "[]")]
    except Exception: ids=[]
    out=[]
    for aid in ids[:8]:
        asset=db.get(Asset,aid)
        if not asset: continue
        try: tags=json.loads(asset.tags or "{}")
        except Exception: tags={}
        vision=tags.get("vision") if isinstance(tags,dict) and isinstance(tags.get("vision"),dict) else {}
        out.append({
            "asset_id":asset.id,
            "subject":vision.get("subject",""),
            "tags":vision.get("tags",[])[:12],
            "quality":asset.ai_score,
        })
    return out

def _create_revision_session(db:Session,slot:EditorialSlot,option:ReviewOption,action:str,note:str)->dict:
    policy=db.get(ProfilePolicy,slot.profile_id)
    if not policy or policy.generation_mode!="fixed_comfy_workflow":
        return {"created":False,"reason":"profile_not_generative"}
    try: brief=json.loads(slot.creative_brief_json or "{}")
    except Exception: brief={}
    if not isinstance(brief,dict): brief={}
    brief["revision"]={
        "action":action,
        "instruction":note.strip(),
        "source_slot_id":slot.id,
        "source_option_id":option.id,
        "source_visuals":_source_visuals(db,option),
        "preserve":["identity","successful visual direction","content tier"],
    }
    session=job_queue.create_session(
        db,slot.profile_id,
        goal=f"{action} from review option {option.id}",
        kind="revision",
        context={"source_slot_id":slot.id,"source_option_id":option.id,"action":action,"note":note[:2000]},
        campaign_id=slot.campaign_id,
    )
    revision=EditorialSlot(
        session_id=session.id,profile_id=slot.profile_id,campaign_id=slot.campaign_id,
        slot_key=f"revision-{option.id}-{session.id}",
        status="MEDIA_QUEUED",scheduled_for=slot.scheduled_for,
        theme=slot.theme,lane="revision",format=slot.format,platform=slot.platform,
        objective=slot.objective,content_tier=slot.content_tier,
        rationale=(slot.rationale+" | Review revision: "+action).strip(" |"),
        media_query=slot.media_query,
        creative_brief_json=json.dumps(brief,ensure_ascii=False),
        research_refs_json=slot.research_refs_json,
        strategy_score=slot.strategy_score,
    )
    db.add(revision);db.flush()
    payload={
        "mode":"fixed_comfy_workflow",
        "slot_id":revision.id,
        "theme":revision.theme,
        "scheduled_for":revision.scheduled_for.isoformat(),
        "format":revision.format,
        "objective":revision.objective,
        "brief":brief,
        "prompt_batch_required":True,
        "workflow_policy":"single_fixed_workflow_prompt_substitution_only",
        "revision":True,
        "source_option_id":option.id,
    }
    job_queue.enqueue(db,session,"revision-media","MEDIA_SELECT_OR_GENERATE",payload=payload,priority=40,max_attempts=3)
    job_queue.enqueue(db,session,"revision-quality","QUALITY",priority=50,max_attempts=3)
    job_queue.enqueue(db,session,"revision-copy","COPY",priority=60,max_attempts=3)
    job_queue.enqueue(db,session,"revision-review","REVIEW",priority=70,max_attempts=3)
    session.status="QUEUED";db.add(session);db.commit()
    return {"created":True,"session_id":session.id,"slot_id":revision.id}

def feedback_action(db:Session,option_id:int,action:str,note:str="")->dict:
    allowed={"MORE_LIKE_THIS","MODIFY","MODIFY_CREATIVE"}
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
    revision=None
    if action in {"MORE_LIKE_THIS","MODIFY_CREATIVE"}:
        revision=_create_revision_session(db,slot,option,action,note)
    return {"slot_id":slot.id,"option_id":option.id,"action":action,"revision":revision}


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
