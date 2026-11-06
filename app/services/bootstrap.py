from __future__ import annotations
import json
from collections import Counter
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    Asset, AssetEmbedding, ContentSession, EditorialSlot, Profile, ProfilePolicy, ReviewOption
)
from . import embedding_service, profile_policy, readiness
from .time_utils import local_now


def report(db:Session,profile_id:str)->dict:
    profile=db.get(Profile,profile_id)
    if not profile:
        raise RuntimeError("Profile not found")
    policy=profile_policy.ensure(db,profile_id)
    assets=db.scalars(select(Asset).where(Asset.profile_id==profile_id)).all()
    counts=Counter(a.media_type for a in assets)
    analyzed=sum(1 for a in assets if a.ai_score is not None)
    embeddings=db.scalar(select(func.count(AssetEmbedding.id)).where(
        AssetEmbedding.profile_id==profile_id
    )) or 0
    now=local_now(policy.audience_timezone or policy.timezone)
    future_slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.scheduled_for>=now,
        EditorialSlot.status.notin_(["REVIEW_REJECTED","ERROR","CANCELLED"])
    ).order_by(EditorialSlot.scheduled_for)).all()
    coverage=max(0,(future_slots[-1].scheduled_for-now).days) if future_slots else 0
    review_ready=db.scalar(select(func.count(ReviewOption.id)).join(
        EditorialSlot,EditorialSlot.id==ReviewOption.slot_id
    ).where(
        EditorialSlot.profile_id==profile_id,
        ReviewOption.status=="READY"
    )) or 0
    active_session=db.scalar(select(ContentSession).where(
        ContentSession.profile_id==profile_id,
        ContentSession.status.in_(["NEW","QUEUED","RUNNING","STRATEGY_READY","PLANNED","WAITING_FOR_HUMAN"])
    ).order_by(ContentSession.created_at.desc()).limit(1))
    system=readiness.build_readiness()
    item_map={x["key"]:x for x in system.get("items",[])}
    blockers=[]
    if not assets and policy.generation_mode=="existing_media":
        blockers.append({"key":"media","detail":"Brak zindeksowanych materiałów dla profilu"})
    if not item_map.get("planner",{}).get("ready"):
        blockers.append({"key":"planner","detail":"Brak lokalnego modelu planującego/copy"})
    if not item_map.get("vision",{}).get("ready"):
        blockers.append({"key":"vision","detail":"Brak lokalnego modelu Vision"})
    if policy.generation_mode=="fixed_comfy_workflow":
        if not item_map.get("comfy_workflow",{}).get("ready"):
            blockers.append({"key":"comfy_workflow","detail":"Brak stałego workflow ComfyUI"})
        if not item_map.get("comfy_output",{}).get("ready"):
            blockers.append({"key":"comfy_output","detail":"Brak katalogu output ComfyUI"})
    elif policy.generation_mode=="comfy_template":
        if not str(policy.generation_template_id or "").strip():
            blockers.append({"key":"generation_template","detail":"Profil generatywny nie ma wybranego template'u ComfyUI"})
    next_action="ready"
    if blockers:
        next_action=blockers[0]["key"]
    elif coverage<21 and not active_session:
        next_action="start_cycle"
    elif review_ready:
        next_action="review"
    return {
        "profile":{"id":profile.id,"name":profile.name,"type":profile.profile_type},
        "policy":profile_policy.as_dict(policy),
        "media":{
            "total":len(assets),"images":counts.get("image",0),"videos":counts.get("video",0),
            "ai_analyzed":analyzed,"embeddings":int(embeddings),
            "embedding_provider_ready":embedding_service.available(),
        },
        "calendar":{"coverage_days":coverage,"future_slots":len(future_slots)},
        "review":{"ready_options":int(review_ready)},
        "active_session":{
            "id":active_session.id,"status":active_session.status
        } if active_session else None,
        "global":{
            "autonomy_enabled":system.get("autonomy_enabled",False),
            "autopublish_enabled":system.get("autopublish_enabled",False),
            "telegram_review_enabled":system.get("telegram_review_enabled",False),
            "research_available":system.get("research_available",[]),
        },
        "blockers":blockers,
        "can_start_cycle":not blockers,
        "next_action":next_action,
    }
