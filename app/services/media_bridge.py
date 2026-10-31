from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import EditorialSlot, PipelineJob, Profile, ContentSession
from . import profile_policy

def media_job_payload(db:Session, slot:EditorialSlot)->dict:
    profile=db.get(Profile,slot.profile_id)
    brief=json.loads(slot.creative_brief_json or "{}")
    policy=profile_policy.get(db,slot.profile_id)
    generation_mode=(policy.generation_mode if policy else "")
    is_ai_model = generation_mode=="fixed_comfy_workflow" or bool(
        not generation_mode and profile and profile.profile_type in {"ai_model","modelka_ai","virtual_model","ai_creator"}
    )
    if is_ai_model:
        return {
            "mode":"fixed_comfy_workflow",
            "slot_id":slot.id,
            "theme":slot.theme,
            "scheduled_for":slot.scheduled_for.isoformat(),
            "format":slot.format,
            "objective":slot.objective,
            "brief":brief,
            "prompt_batch_required":True,
            "workflow_policy":"single_fixed_workflow_prompt_substitution_only",
        }
    return {
        "mode":"existing_media",
        "slot_id":slot.id,
        "theme":slot.theme,
        "scheduled_for":slot.scheduled_for.isoformat(),
        "format":slot.format,
        "objective":slot.objective,
        "media_query":slot.media_query,
        "brief":brief,
        "ranking":["semantic_relevance","ai_quality","diversity","recent_usage_penalty"],
    }

def enqueue_slot_media_jobs(db:Session, session:ContentSession)->dict:
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.session_id==session.id,
        EditorialSlot.status=="PLANNED"
    ).order_by(EditorialSlot.scheduled_for)).all()
    if not slots:
        return {"session_id":session.id,"created":0,"existing":0,"job_ids":[]}

    policy=profile_policy.get(db,session.profile_id)
    generation_mode=policy.generation_mode if policy else "existing_media"

    # Binding AI-model decision: one LLM prompt-planning call for the WHOLE session,
    # followed by one fixed ComfyUI workflow applied to every generated candidate.
    if generation_mode=="fixed_comfy_workflow":
        key="media-ai-session"
        job=db.scalar(select(PipelineJob).where(
            PipelineJob.session_id==session.id,
            PipelineJob.job_key==key
        ))
        if job:
            return {"session_id":session.id,"created":0,"existing":1,"job_ids":[job.id]}
        payload={
            "mode":"fixed_comfy_session",
            "slot_ids":[x.id for x in slots],
            "workflow_policy":"single_fixed_workflow_prompt_substitution_only",
            "one_llm_call_for_session":True,
        }
        job=PipelineJob(
            session_id=session.id,profile_id=session.profile_id,job_key=key,
            job_type="MEDIA_SELECT_OR_GENERATE",status="PENDING",priority=40,
            max_attempts=3,payload_json=json.dumps(payload,ensure_ascii=False)
        )
        db.add(job);db.flush()
        for slot in slots:
            slot.status="MEDIA_QUEUED"
            db.add(slot)
        db.commit()
        return {"session_id":session.id,"created":1,"existing":0,"job_ids":[job.id],"mode":"fixed_comfy_session"}

    created=existing=0
    ids=[]
    for slot in slots:
        key=f"media-slot-{slot.id}"
        job=db.scalar(select(PipelineJob).where(
            PipelineJob.session_id==session.id,PipelineJob.job_key==key
        ))
        if job:
            existing+=1;ids.append(job.id);continue
        payload=media_job_payload(db,slot)
        job=PipelineJob(
            session_id=session.id,profile_id=session.profile_id,job_key=key,
            job_type="MEDIA_SELECT_OR_GENERATE",status="PENDING",priority=40,
            max_attempts=3,payload_json=json.dumps(payload,ensure_ascii=False)
        )
        db.add(job);db.flush()
        slot.status="MEDIA_QUEUED"
        created+=1;ids.append(job.id)
    db.commit()
    return {"session_id":session.id,"created":created,"existing":existing,"job_ids":ids,"mode":"existing_media"}
