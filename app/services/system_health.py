from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Asset, ContentSession, EditorialSlot, PipelineJob, Profile, ProviderConnection, PublicationAttempt
from . import provider_connections
from . import autonomy, scheduler, embedding_service, profile_policy, lmstudio_manager

def _env(name:str)->bool:
    return bool(os.getenv(name,"").strip())

def _path_state(value:str)->dict:
    if not value:
        return {"configured":False,"exists":False,"value":""}
    p=Path(value)
    return {"configured":True,"exists":p.exists(),"value":str(p)}

def build_health(db:Session,workspace_id:str|None=None)->dict:
    profile_stmt=select(Profile).where(Profile.active.is_(True))
    if workspace_id:
        profile_stmt=profile_stmt.where(Profile.workspace_id==workspace_id)
    profiles=db.scalars(profile_stmt.order_by(Profile.created_at)).all()
    profile_ids=[p.id for p in profiles]
    connection_rows=list(db.scalars(select(ProviderConnection).where(
        ProviderConnection.workspace_id==workspace_id
    ).order_by(ProviderConnection.profile_id,ProviderConnection.provider)).all()) if workspace_id else []
    jobs_base=select(func.count(PipelineJob.id))
    sessions_base=select(func.count(ContentSession.id))
    publication_base=select(func.count(PublicationAttempt.id))
    if workspace_id:
        jobs_base=jobs_base.where(PipelineJob.profile_id.in_(profile_ids or ["__none__"]))
        sessions_base=sessions_base.where(ContentSession.profile_id.in_(profile_ids or ["__none__"]))
        publication_base=publication_base.where(PublicationAttempt.profile_id.in_(profile_ids or ["__none__"]))
    jobs_total=db.scalar(jobs_base) or 0
    jobs_pending=db.scalar(jobs_base.where(PipelineJob.status=="PENDING")) or 0
    jobs_running=db.scalar(jobs_base.where(PipelineJob.status.in_(["RUNNING","WAITING_EXTERNAL"]))) or 0
    jobs_failed=db.scalar(jobs_base.where(PipelineJob.status=="FAILED")) or 0
    sessions_active=db.scalar(sessions_base.where(
        ContentSession.status.in_(["NEW","QUEUED","RUNNING","STRATEGY_READY","PLANNED","WAITING_FOR_HUMAN"])
    )) or 0
    publication_unknown=db.scalar(publication_base.where(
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
            "policy":profile_policy.as_dict_for_profile(db,policy),
            "assets":assets,"analyzed_assets":analyzed,
            "calendar_slots":future,"review_slots":review,
        }
        profile_rows.append(row)
        if policy and policy.autonomy_enabled and assets==0 and policy.generation_mode=="existing_media":
            warnings.append(f"{profile.name}: autonomia włączona, ale biblioteka nie ma assetów")
        if policy and policy.generation_mode=="comfy_template" and not str(policy.generation_template_id or "").strip():
            warnings.append(f"{profile.name}: profil generatywny nie ma wybranego template'u ComfyUI")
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
        "provider_connections":{
            "total":len(connection_rows),
            "connected":sum(row.status=="connected" for row in connection_rows),
            "reauth_required":sum(row.status=="reauth_required" for row in connection_rows),
            "error":sum(row.status=="error" for row in connection_rows),
            "items":[provider_connections.serialize(row) for row in connection_rows],
        },
        "profiles":profile_rows,
    }
