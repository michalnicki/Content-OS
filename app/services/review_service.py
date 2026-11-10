from __future__ import annotations
import json
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import (
    Asset, ContentSession, EditorialSlot, Post, PostAsset, Profile, ProfilePolicy, ReviewFeedback, ReviewOption
)
from . import copy_agent, job_queue

def list_review_groups(db:Session,profile_id:str,limit:int=50)->list[dict]:
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.status=="WAITING_FOR_HUMAN"
    ).order_by(EditorialSlot.created_at,EditorialSlot.id).limit(limit)).all()
    groups=[]
    for slot in slots:
        options=db.scalars(select(ReviewOption).where(
            ReviewOption.slot_id==slot.id,
            ReviewOption.status=="READY"
        ).order_by(ReviewOption.option_no)).all()
        if not options:
            continue
        out=[]
        session=db.get(ContentSession,slot.session_id)
        profile=db.get(Profile,profile_id)
        for option in options:
            ids=json.loads(option.asset_ids_json or "[]")
            assets=[]
            for aid in ids:
                asset=db.get(Asset,aid)
                if asset and asset.profile_id==profile_id:
                    assets.append({
                        "id":asset.id,"filename":asset.filename,"media_type":asset.media_type,
                        "preview_url":f"/api/assets/{asset.id}/preview","quality_score":asset.ai_score
                    })
            out.append({
                "id":option.id,"option_no":option.option_no,"caption":option.caption,
                "rationale":option.rationale,"score":option.score,"assets":assets
            })
        groups.append({
            "profile_id":profile_id,"profile_name":profile.name if profile else profile_id,
            "session_id":slot.session_id,"origin":session.kind if session else "session",
            "created_at":slot.created_at.isoformat(),"scheduling_error":slot.scheduling_error,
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
        if option.status!="APPROVED":
            raise ValueError("Another option was approved for this slot")
        return approval_result(db,slot,option)
    if option.status != "READY":
        raise ValueError("Only READY options can be approved")
    claim = db.execute(update(EditorialSlot).where(
        EditorialSlot.id == slot.id, EditorialSlot.post_id.is_(None),
        EditorialSlot.status == "WAITING_FOR_HUMAN",
    ).values(status="APPROVING"), execution_options={"synchronize_session": False})
    if claim.rowcount != 1:
        db.rollback();db.refresh(slot);db.refresh(option)
        if slot.post_id and option.status=="APPROVED":return approval_result(db,slot,option)
        raise ValueError("Review changed in another request; refresh before approving")
    # The slot claim holds the SQLite write transaction while identity eligibility is checked.
    from . import identities, quality_orchestrator
    try:
        if identities.check_slot_binding(db,slot) and not quality_orchestrator.review_media_verified(db,slot):
            raise ValueError("Identity inputs changed; fresh QA is required before Review approval")
    except (ValueError,identities.workspace_scope.TenantAccessDenied):
        db.rollback();raise
    db.refresh(option)
    if option.status!="READY":
        db.rollback();raise ValueError("Review decision changed")
    from . import scheduler
    when,error=scheduler.choose_review_time(db,slot.profile_id,slot.scheduled_for)
    slot.scheduling_error=error
    ids=json.loads(option.asset_ids_json or "[]")
    if any(not db.get(Asset,aid) or db.get(Asset,aid).profile_id!=slot.profile_id for aid in ids):
        db.rollback();raise ValueError("Review media outside profile")
    post=Post(
        profile_id=slot.profile_id,
        campaign_id=slot.campaign_id,
        title=slot.theme[:250],
        format=slot.format,
        category=slot.theme[:64],
        content_tier=slot.content_tier,
        caption=option.caption,
        platforms=json.dumps([slot.platform],ensure_ascii=False),
        status="SCHEDULED" if when and slot.platform!="facebook" else "APPROVED", review_state="APPROVED",
        publish_at=when,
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
    slot.status=post.status
    if when:slot.scheduled_for=when
    slot.post_id=post.id
    db.add(slot)
    from . import distribution_service
    if distribution_service.facebook(post):distribution_service.ensure(db,post)
    db.add(ReviewFeedback(profile_id=slot.profile_id,slot_id=slot.id,option_id=option.id,action="APPROVE"))
    db.commit()
    # Internal approval/materialization is already committed. Replays never repeat handoff.
    handoff_approved(db,post,slot)
    return approval_result(db,slot,option)


def handoff_approved(db:Session,post:Post,slot:EditorialSlot|None=None):
    from . import distribution_service
    policy=db.get(ProfilePolicy,post.profile_id)
    if distribution_service.facebook(post):
        row=distribution_service.ensure(db,post)
        db.commit()
        if post.publish_at and policy and policy.publishing_enabled:
            try:
                distribution_service.schedule(db,post)
            except Exception as exc:
                db.rollback()
                row=distribution_service.get(db,post)
                if row:row.error=str(exc)[:2000]
                if slot:slot.scheduling_error=str(exc)[:2000]
                db.commit()
                return str(exc)[:2000]
    elif post.publish_at:
        post.status="SCHEDULED"
        if slot:slot.status="SCHEDULED"
        db.commit()
    return ""


def approval_result(db:Session,slot:EditorialSlot,option:ReviewOption)->dict:
    post=db.get(Post,slot.post_id)
    policy=db.get(ProfilePolicy,slot.profile_id)
    from . import distribution_service
    distribution=distribution_service.get(db,post)
    error=slot.scheduling_error if post.publish_at is None else (distribution.error if distribution else "")
    return {"slot_id":slot.id,"option_id":option.id,"post_id":slot.post_id,"status":post.status,
            "publish_at":post.publish_at,"scheduling_status":"BLOCKED" if error else "INTERNAL_SCHEDULED" if post.publish_at else "APPROVED",
            "scheduling_error":error,"publishing_enabled":bool(policy and policy.publishing_enabled)}


def approve_manual_post(db:Session,post:Post)->dict:
    if post.review_state=="APPROVED":
        from . import distribution_service
        row=distribution_service.get(db,post)
        error=row.error if row else ""
        return {"post_id":post.id,"status":post.status,"publish_at":post.publish_at,"scheduling_error":error,"scheduling_status":"BLOCKED" if error else "INTERNAL_SCHEDULED" if post.publish_at else "APPROVED"}
    if post.status!="WAITING_FOR_HUMAN" or post.review_state!="IN_REVIEW":
        raise ValueError("Only undecided posts can be approved")
    from . import distribution_service
    row=distribution_service.get(db,post)
    if row and (row.remote_id or row.state in distribution_service.BLOCKED):
        raise ValueError("Synchronize or cancel the existing provider object before Review")
    claim=db.execute(update(Post).where(Post.id==post.id,Post.status=="WAITING_FOR_HUMAN",Post.review_state=="IN_REVIEW").values(status="APPROVED",review_state="APPROVED"))
    if claim.rowcount!=1:db.rollback();raise ValueError("Review changed; refresh")
    from . import scheduler
    post.publish_at,error=scheduler.choose_review_time(db,post.profile_id,post.publish_at,post.id)
    if error:
        db.rollback();raise ValueError(error)
    if distribution_service.facebook(post):distribution_service.ensure(db,post)
    else:post.status="SCHEDULED"
    db.commit()
    error=handoff_approved(db,post)
    return {"post_id":post.id,"status":post.status,"publish_at":post.publish_at,"scheduling_error":error,"scheduling_status":"BLOCKED" if error else "INTERNAL_SCHEDULED"}


def reject_option(db:Session,option_id:int,note:str="")->dict:
    option=db.get(ReviewOption,option_id)
    if not option:
        raise RuntimeError("Review option not found")
    slot=db.get(EditorialSlot,option.slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    if option.status=="REJECTED":
        return {"slot_id":slot.id,"option_id":option.id,"status":option.status}
    claim=db.execute(update(EditorialSlot).where(EditorialSlot.id==slot.id,EditorialSlot.post_id.is_(None),EditorialSlot.status=="WAITING_FOR_HUMAN").values(status="WAITING_FOR_HUMAN"))
    if claim.rowcount!=1 or option.status!="READY":
        db.rollback();raise ValueError("Only undecided options can be rejected")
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
    claim=db.execute(update(EditorialSlot).where(EditorialSlot.id==slot.id,EditorialSlot.post_id.is_(None),EditorialSlot.status=="WAITING_FOR_HUMAN").values(status="WAITING_FOR_HUMAN"))
    if claim.rowcount!=1:
        db.rollback();raise ValueError("Only undecided options can be edited")
    if option.caption==new_caption:
        return {"slot_id":slot.id,"option_id":option.id,"status":option.status,"caption":option.caption}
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


def feed(db:Session,profile_id:str,limit:int=50)->dict:
    """One deterministic queue, derived from existing slots/options and manual Posts."""
    from sqlalchemy import exists
    groups=list_review_groups(db,profile_id,limit)
    manual=select(Post).where(Post.profile_id==profile_id,Post.status=="WAITING_FOR_HUMAN",Post.review_state=="IN_REVIEW",
        ~exists().where(EditorialSlot.post_id==Post.id))
    posts=db.scalars(manual.order_by(Post.created_at,Post.id).limit(limit)).all()
    profile=db.get(Profile,profile_id)
    for post in posts:
        assets=[]
        for link in db.scalars(select(PostAsset).where(PostAsset.post_id==post.id).order_by(PostAsset.position)).all():
            asset=db.get(Asset,link.asset_id)
            if asset and asset.profile_id==profile_id:
                assets.append(dict(id=asset.id,filename=asset.filename,media_type=asset.media_type,preview_url=f"/api/assets/{asset.id}/preview"))
        groups.append(dict(manual_post_id=post.id,profile_id=profile_id,profile_name=profile.name if profile else profile_id,
            origin="manual",created_at=post.created_at.isoformat(),theme=post.title,format=post.format,
            platform=", ".join(json.loads(post.platforms or "[]")),scheduled_for=post.publish_at,
            rationale="Post utworzony ręcznie.",options=[dict(id=f"manual-{post.id}",caption=post.caption,assets=assets,score=None)]))
    groups.sort(key=lambda g:(g["created_at"],f"post-{g['manual_post_id']}" if g.get("manual_post_id") else f"slot-{g['slot_id']}"))
    slot_count=db.scalar(select(func.count(EditorialSlot.id)).where(EditorialSlot.profile_id==profile_id,EditorialSlot.status=="WAITING_FOR_HUMAN",
        exists().where(ReviewOption.slot_id==EditorialSlot.id,ReviewOption.status=="READY"))) or 0
    manual_count=db.scalar(select(func.count()).select_from(manual.subquery())) or 0
    feedback=db.scalar(select(ReviewFeedback).where(ReviewFeedback.profile_id==profile_id,ReviewFeedback.action=="APPROVE").order_by(ReviewFeedback.id.desc()).limit(1))
    last=None
    if feedback:
        slot=db.get(EditorialSlot,feedback.slot_id)
        option=db.get(ReviewOption,feedback.option_id) if feedback.option_id else None
        if slot and slot.post_id and option:last=approval_result(db,slot,option)
    latest_manual=db.scalar(select(Post).where(Post.profile_id==profile_id,Post.review_state=="APPROVED",
        ~exists().where(EditorialSlot.post_id==Post.id)).order_by(Post.updated_at.desc(),Post.id.desc()).limit(1))
    if latest_manual and (not feedback or latest_manual.updated_at>feedback.created_at):
        from . import distribution_service
        row=distribution_service.get(db,latest_manual)
        error=row.error if row else ""
        last={"post_id":latest_manual.id,"status":latest_manual.status,"publish_at":latest_manual.publish_at,
              "scheduling_error":error,"scheduling_status":"BLOCKED" if error else "INTERNAL_SCHEDULED" if latest_manual.publish_at else "APPROVED"}
    return {"items":groups[:limit],"remaining":slot_count+manual_count,"last_decision":last,
            "publishing_enabled":bool(db.get(ProfilePolicy,profile_id) and db.get(ProfilePolicy,profile_id).publishing_enabled)}
