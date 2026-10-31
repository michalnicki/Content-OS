from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Asset, ContentSession, EditorialSlot, PipelineJob, Profile, PublicationAttempt
from . import autonomy, scheduler, embedding_service, profile_policy, lmstudio_manager

def _env(name:str)->bool:
    return bool(os.getenv(name,"").strip())

def _path_state(value:str)->dict:
    if not value:
        return {"configured":False,"exists":False,"value":""}
    p=Path(value)
    return {"configured":True,"exists":p.exists(),"value":str(p)}

def build_health(db:Session)->dict:
    profiles=db.scalars(select(Profile).where(Profile.active.is_(True)).order_by(Profile.created_at)).all()
    jobs_total=db.scalar(select(func.count(PipelineJob.id))) or 0
    jobs_pending=db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.status=="PENDING")) or 0
    jobs_running=db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.status.in_(["RUNNING","WAITING_EXTERNAL"]))) or 0
    jobs_failed=db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.status=="FAILED")) or 0
    sessions_active=db.scalar(select(func.count(ContentSession.id)).where(
        ContentSession.status.in_(["NEW","QUEUED","RUNNING","STRATEGY_READY","PLANNED","WAITING_FOR_HUMAN"])
    )) or 0
    publication_unknown=db.scalar(select(func.count(PublicationAttempt.id)).where(
        PublicationAttempt.status=="UNKNOWN"
    )) or 0
    warnings=[]
    profile_rows=[]
    for profile in profiles:
        policy=profile_policy.get(db,profile.id)
        future=db.scalar(select(func.count(EditorialSlot.id)).where(
            EditorialSlot.profile_id==profile.id,
            EditorialSlot.status.notin_(["REVIEW_REJECTED","ERROR","CANCELLED"])
        )) or 0
        review=db.scalar(select(func.count(EditorialSlot.id)).where(
            EditorialSlot.profile_id==profile.id,
            EditorialSlot.status=="WAITING_FOR_HUMAN"
        )) or 0
        assets=db.scalar(select(func.count(Asset.id)).where(Asset.profile_id==profile.id)) or 0
        analyzed=db.scalar(select(func.count(Asset.id)).where(
            Asset.profile_id==profile.id,Asset.ai_score.is_not(None)
        )) or 0
        row={
            "id":profile.id,"name":profile.name,
            "policy":profile_policy.as_dict(policy),
            "assets":assets,"analyzed_assets":analyzed,
            "calendar_slots":future,"review_slots":review,
        }
        profile_rows.append(row)
        if policy and policy.autonomy_enabled and assets==0 and policy.generation_mode=="existing_media":
            warnings.append(f"{profile.name}: autonomia włączona, ale biblioteka nie ma assetów")
    planner_model=_env("CONTENT_OS_PLANNER_MODEL")
    vision_model=_env("CONTENT_OS_VISION_MODEL")
    embedding_model=_env("CONTENT_OS_EMBEDDING_MODEL")
    workflow=_path_state(os.getenv("COMFYUI_MODEL_WORKFLOW_FILE",""))
    comfy_output=_path_state(os.getenv("COMFYUI_OUTPUT_DIR",""))
    if autonomy.enabled() and not planner_model:
        warnings.append("Autonomia jest włączona, ale brak CONTENT_OS_PLANNER_MODEL")
    if autonomy.enabled() and not vision_model:
        warnings.append("Autonomia jest włączona, ale brak CONTENT_OS_VISION_MODEL")
    ai_generation=any((x["policy"] or {}).get("generation_mode")=="fixed_comfy_workflow" and (x["policy"] or {}).get("autonomy_enabled") for x in profile_rows)
    if ai_generation and not workflow["exists"]:
        warnings.append("Profil generatywny ma autonomię, ale brak stałego workflow ComfyUI")
    if ai_generation and not comfy_output["exists"]:
        warnings.append("Profil generatywny ma autonomię, ale brak COMFYUI_OUTPUT_DIR")
    state="ok"
    if publication_unknown:
        warnings.append(f"{publication_unknown} publication attempt(s) require remote-state reconciliation")
    if warnings or jobs_failed or publication_unknown:
        state="warning"
    if jobs_failed>5:
        state="error"
    return {
        "state":state,
        "warnings":warnings,
        "runtime":{
            "autonomy_enabled":autonomy.enabled(),
            "scheduler_enabled":scheduler.enabled(),
            "planner_model":planner_model,
            "vision_model":vision_model,
            "embedding_model":embedding_model,
            "embedding_available":embedding_service.available(),
            "lmstudio_gpu_handoff":lmstudio_manager.enabled(),
            "comfy_workflow":workflow,
            "comfy_output":comfy_output,
        },
        "pipeline":{
            "jobs_total":jobs_total,"jobs_pending":jobs_pending,
            "jobs_running":jobs_running,"jobs_failed":jobs_failed,
            "active_sessions":sessions_active,
            "publication_unknown":publication_unknown,
        },
        "profiles":profile_rows,
    }
