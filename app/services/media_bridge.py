from __future__ import annotations
import json
import os
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import EditorialSlot, PipelineJob, Profile, ContentSession
from . import profile_policy

def media_job_payload(db:Session, slot:EditorialSlot)->dict:
    profile=db.get(Profile,slot.profile_id)
    brief=json.loads(slot.creative_brief_json or "{}")
    policy=profile_policy.get(db,slot.profile_id)
    generation_mode=(policy.generation_mode if policy else "")
    if generation_mode=="comfy_template":
        template_id=str(getattr(policy,"generation_template_id","") or "").strip()
        return {
            "mode":"comfy_template",
            "template_id":template_id,
            "slot_id":slot.id,
            "theme":slot.theme,
            "scheduled_for":slot.scheduled_for.isoformat(),
            "format":slot.format,
            "objective":slot.objective,
            "brief":brief,
            "prompt_batch_required":True,
        }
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
        budget=max(18,int(os.getenv("CONTENT_OS_GENERATION_SESSION_PROMPT_BUDGET","60") or "60"))
        groups=[];current=[];used=0
        for slot in slots:
            cost=18 if slot.format=="carousel" else 12
            if current and used+cost>budget:
                groups.append(current);current=[];used=0
            current.append(slot);used+=cost
        if current:groups.append(current)

        created=existing=0;ids=[]
        for idx,group in enumerate(groups,start=1):
            key=f"media-ai-session-{idx:03d}"
            job=db.scalar(select(PipelineJob).where(
                PipelineJob.session_id==session.id,
                PipelineJob.job_key==key
            ))
            if job:
                existing+=1;ids.append(job.id);continue
            payload={
                "mode":"fixed_comfy_session",
                "generation_session_no":idx,
                "slot_ids":[x.id for x in group],
                "candidate_budget":sum(18 if x.format=="carousel" else 12 for x in group),
                "workflow_policy":"single_fixed_workflow_prompt_substitution_only",
                "one_llm_call_for_session":True,
            }
            job=PipelineJob(
                session_id=session.id,profile_id=session.profile_id,job_key=key,
                job_type="MEDIA_SELECT_OR_GENERATE",status="PENDING",priority=40,
                max_attempts=3,payload_json=json.dumps(payload,ensure_ascii=False)
            )
            db.add(job);db.flush();ids.append(job.id);created+=1
            for slot in group:
                slot.status="MEDIA_QUEUED";db.add(slot)
        db.commit()
        return {
            "session_id":session.id,"created":created,"existing":existing,"job_ids":ids,
            "mode":"fixed_comfy_session","generation_sessions":len(groups),"prompt_budget":budget
        }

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
    return {"session_id":session.id,"created":created,"existing":existing,"job_ids":ids,"mode":generation_mode or "existing_media"}
