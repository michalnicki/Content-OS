from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from .job_errors import TerminalJobError
from ..models import ContentSession, EditorialSlot, PipelineJob, Profile
from ..research import collect_research
from ..research.topics import build_topics
from ..research.synthesizer import synthesize
from . import (
    copy_agent, job_queue, library_indexer, media_bridge, media_worker, performance_ingest,
    quality_orchestrator, session_planner, strategy_engine, theme_classifier, profile_policy, lmstudio_manager, creative_planner
)

SUPPORTED={
    "RESEARCH","STRATEGY","SESSION_PLAN","CREATIVE_PLAN","MEDIA_INDEX","MEDIA","MEDIA_SELECT_OR_GENERATE",
    "QUALITY","COPY","REVIEW","ARTIFACT_PLAN"
}

def _run_research(db:Session,job:PipelineJob)->dict:
    profile=db.get(Profile,job.profile_id)
    if not profile:raise RuntimeError("Profile not found")
    performance={"instagram":{"skipped":True},"facebook":{"skipped":True},"tiktok":{"skipped":True}}
    try:
        performance["instagram"]=performance_ingest.ingest_instagram_performance(db,job.profile_id,50)
    except Exception as exc:
        performance["instagram"]={"error":str(exc)}
    try:
        performance["facebook"]=performance_ingest.ingest_facebook_performance(db,job.profile_id,50)
    except Exception as exc:
        performance["facebook"]={"error":str(exc)}
    try:
        performance["tiktok"]=performance_ingest.ingest_tiktok_performance(db,job.profile_id,50)
    except Exception as exc:
        performance["tiktok"]={"error":str(exc)}
    classification={"skipped":True}
    try:
        classification=theme_classifier.classify_recent(db,job.profile_id,60)
    except Exception as exc:
        classification={"error":str(exc)}
    policy=profile_policy.get(db,job.profile_id)
    region=policy.region if policy else "PL"
    topics=build_topics(db,profile,12)
    research=collect_research(db,job.profile_id,topics,region,20)
    try:
        synthesis=synthesize(db,job.profile_id,12)
    except Exception as exc:
        synthesis={"error":str(exc)}
    return {"performance":performance,"classification":classification,"topics":topics,"research":research,"synthesis":synthesis}

def _run_strategy(db:Session,job:PipelineJob)->dict:
    session=db.get(ContentSession,job.session_id)
    horizon=json.loads(session.context_json or "{}").get("horizon_days",30) if session else 30
    strategy=strategy_engine.build_strategy(db,job.profile_id,horizon)
    if session:
        current={}
        try:current=json.loads(session.plan_json or "{}")
        except Exception:pass
        current["strategy"]=strategy
        session.plan_json=json.dumps(current,ensure_ascii=False)
        session.status="STRATEGY_READY";db.commit()
    return strategy

def _run_plan(db:Session,job:PipelineJob)->dict:
    session=db.get(ContentSession,job.session_id)
    if not session:raise RuntimeError("Session not found")
    existing=db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id)).all()
    if session.kind=="content_run" and existing:
        return {"slots":len(existing),"resumed":True}
    horizon=json.loads(session.context_json).get("horizon_days",30)
    plan=session_planner.build_session_plan(db,session,horizon)
    stored=session_planner.persist_plan(db,session,plan)
    return {"slots":len(stored),"plan":plan}


def _run_creative_plan(db:Session,job:PipelineJob)->dict:
    return creative_planner.enrich_session(db,job.session_id,job.profile_id)

def _run_media_index(db:Session,job:PipelineJob)->dict:
    import os
    payload=json.loads(job.payload_json or "{}")
    batch_no=int(payload.get("batch_no") or 1)
    processed_total=int(payload.get("processed_total") or 0)
    batch_size=max(1,int(os.getenv("CONTENT_OS_INDEX_BATCH_SIZE","16") or "16"))
    target=max(batch_size,int(os.getenv("CONTENT_OS_BOOTSTRAP_INDEX_TARGET","192") or "192"))
    result=library_indexer.process_batch(db,job.profile_id,batch_size)
    new_total=processed_total+int(result.get("processed") or 0)
    if result.get("remaining_estimate",0)>0 and new_total<target and result.get("processed",0)>0:
        session=db.get(ContentSession,job.session_id)
        if session:
            job_queue.enqueue(
                db,session,f"index-{batch_no+1}","MEDIA_INDEX",
                payload={"batch_no":batch_no+1,"processed_total":new_total},
                priority=35,max_attempts=3
            )
    result["batch_no"]=batch_no
    result["processed_total"]=new_total
    result["target"]=target
    return result

def _run_media_stage(db:Session,job:PipelineJob)->dict:
    session=db.get(ContentSession,job.session_id)
    if not session:raise RuntimeError("Session not found")
    result=media_bridge.enqueue_slot_media_jobs(db,session)
    if session.kind=="content_run":
        media_jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session.id, PipelineJob.job_type=="MEDIA_SELECT_OR_GENERATE")).all()
        for media in media_jobs:
            payload=json.loads(media.payload_json)
            for sid in payload.get("slot_ids") or [payload.get("slot_id")]:
                for kind,dependency,priority in [("QUALITY",media.job_key,41),("COPY",f"quality-slot-{sid}",42)]:
                    key=f"{kind.lower()}-slot-{sid}"
                    if not db.scalar(select(PipelineJob.id).where(PipelineJob.session_id==session.id,PipelineJob.job_key==key)):
                        db.add(PipelineJob(session_id=session.id,profile_id=session.profile_id,job_key=key,job_type=kind,priority=priority,max_attempts=3,payload_json=json.dumps({"slot_id":sid,"depends_on":dependency})))
        db.commit()
    return result

def _run_slot_stage(db:Session,job:PipelineJob,payload:dict)->dict:
    if not isinstance(payload.get("slot_id"),int) or not isinstance(payload.get("depends_on"),str) or not payload["depends_on"]:
        raise TerminalJobError("Invalid persisted slot/dependency contract")
    slot=db.get(EditorialSlot,payload["slot_id"])
    if not slot or slot.session_id!=job.session_id or slot.profile_id!=job.profile_id:
        raise TerminalJobError("Slot outside job session/profile")
    if not quality_orchestrator.review_media_verified(db,slot):
        # An old option/READY slot is not evidence of completed QA.
        if job.job_type=="COPY" and slot.status in {"QUALITY_READY","WAITING_FOR_HUMAN"}:
            from ..models import ReviewOption
            for option in db.scalars(select(ReviewOption).where(ReviewOption.slot_id==slot.id)).all():
                option.status="COPY_PENDING"
            slot.status="QUALITY_GAP";db.commit()
            raise TerminalJobError("Review media lacks verified QA; run Quality before Copy")
    elif slot.status in {"WAITING_FOR_HUMAN","APPROVED","SCHEDULED","PUBLISHED"}:
        return {"slot_id":slot.id,"reused":True}
    if slot.status.endswith("_GAP") and slot.status not in {"QUALITY_GAP","COPY_GAP"}:
        return {"slot_id":slot.id,"gap":slot.status}
    dependency=db.scalar(select(PipelineJob).where(PipelineJob.session_id==job.session_id,PipelineJob.job_key==payload["depends_on"]))
    if not dependency:
        raise TerminalJobError("Missing persisted job dependency")
    if (dependency.status=="FAILED" and slot.status not in {"GENERATED","MEDIA_SELECTED"}) or (job.job_type=="COPY" and slot.status!="QUALITY_READY"):
        return {"slot_id":slot.id,"gap":slot.status}
    lmstudio_manager.restore_for_ai_stage(job.job_type.lower())
    if job.job_type=="QUALITY":
        profile=db.get(Profile,job.profile_id)
        result=quality_orchestrator.build_review_candidates(db,slot,profile.description if profile else "")
        if result.get("errors") and not result.get("options"):
            error_type=RuntimeError if any(e.get("retryable",True) for e in result["errors"]) else TerminalJobError
            raise error_type(json.dumps(result["errors"],ensure_ascii=False))
        return result
    result=copy_agent.write_slot_copy(db,slot)
    if not result.get("updated"):
        # A committed copy can survive a crash before the job completion receipt.
        from ..models import ReviewOption
        ready=db.scalar(select(ReviewOption.id).where(ReviewOption.slot_id==slot.id,ReviewOption.status=="READY",ReviewOption.caption!=""))
        if ready:
            slot.status="WAITING_FOR_HUMAN";db.commit()
        else:
            raise ValueError("Copy model returned no usable caption")
    return result


def _run_quality(db:Session,job:PipelineJob)->dict:
    profile=db.get(Profile,job.profile_id)
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.session_id==job.session_id,
        EditorialSlot.status.in_(["MEDIA_SELECTED","GENERATED","MEDIA_GAP"])
    ).order_by(EditorialSlot.scheduled_for)).all()
    done=[];errors=[]
    for slot in slots:
        if slot.status=="MEDIA_GAP":
            errors.append({"slot_id":slot.id,"error":"Brak wystarczających materiałów"})
            continue
        try:
            done.append(quality_orchestrator.build_review_candidates(
                db,slot,profile.description if profile else ""
            ))
        except Exception as exc:
            db.rollback();errors.append({"slot_id":slot.id,"error":str(exc)})
            slot.status="QUALITY_GAP";db.commit()
    return {"processed":len(done),"results":done,"errors":errors}

def _run_copy(db:Session,job:PipelineJob)->dict:
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.session_id==job.session_id,
        EditorialSlot.status=="QUALITY_READY"
    ).order_by(EditorialSlot.scheduled_for)).all()
    results=[];errors=[]
    for slot in slots:
        try:
            result=copy_agent.write_slot_copy(db,slot)
            if not result.get("updated"):
                slot.status="COPY_GAP";db.commit()
            results.append(result)
        except Exception as exc:
            db.rollback();errors.append({"slot_id":slot.id,"error":str(exc)})
            slot.status="COPY_GAP";db.commit()
    return {"processed":len(results),"results":results,"errors":errors}

def _run_review(db:Session,job:PipelineJob)->dict:
    session=db.get(ContentSession,job.session_id)
    ready=db.scalars(select(EditorialSlot).where(
        EditorialSlot.session_id==job.session_id,
        EditorialSlot.status=="WAITING_FOR_HUMAN"
    )).all()
    if session:
        session.status="WAITING_FOR_HUMAN";db.commit()
    return {"ready_slots":len(ready),"slot_ids":[x.id for x in ready]}

def run_job(db:Session,job:PipelineJob)->dict:
    session=db.get(ContentSession,job.session_id)
    if session and session.kind=="content_run":
        from .content_runs import ALLOWED_STAGES
        if session.status in {"PAUSED", "CANCELLED"}:
            raise RuntimeError("Content Run is paused or cancelled")
        if job.job_type not in ALLOWED_STAGES:
            raise RuntimeError("Content Run terminates at Review; stage not permitted")
        if job.status=="DONE":
            return json.loads(job.result_json or "{}")
        if job.status in {"FAILED", "CANCELLED", "WAITING_EXTERNAL"}:
            raise RuntimeError("Job cannot be replayed; reconcile or resume its persisted state")
    if job.job_type not in SUPPORTED:
        raise RuntimeError(f"Brak wykonawcy dla job_type={job.job_type}")
    try:
        from . import multi_profile
        if session and session.kind==multi_profile.GROUP:raise TerminalJobError('Coordination session has no executable pipeline jobs')
        if session and session.parent_session_id:
            try:multi_profile.validate_child(db,session,job)
            except ValueError as exc:raise TerminalJobError(str(exc)) from exc
        if job.status!="RUNNING":
            job.status="RUNNING";job.attempts+=1;db.commit()
        deferred=False
        try:
            payload=json.loads(job.payload_json or "{}")
        except (ValueError,TypeError) as exc:
            raise TerminalJobError("Invalid persisted job payload") from exc
        if not isinstance(payload,dict):
            raise TerminalJobError("Job payload must be an object")
        slot_stage=session and session.kind=="content_run" and job.job_type in {"QUALITY","COPY"} and "depends_on" in payload
        fanout_summary=session and session.kind=="content_run" and job.job_type in {"QUALITY","COPY"} and not slot_stage and db.scalar(select(PipelineJob.id).where(PipelineJob.session_id==session.id,PipelineJob.job_key.like("quality-slot-%")))
        if slot_stage:
            result=_run_slot_stage(db,job,payload)
            job_queue.finish(db,job,result)
            return result
        if fanout_summary:
            result={"per_slot_jobs":True}
            job_queue.finish(db,job,result)
            return result
        if job.job_type=="ARTIFACT_PLAN":
            from . import production_artifacts
            result=production_artifacts.generate_run(db,session)
        elif job.job_type=="RESEARCH":
            lmstudio_manager.restore_for_ai_stage("research")
            result=_run_research(db,job)
        elif job.job_type=="STRATEGY":result=_run_strategy(db,job)
        elif job.job_type=="SESSION_PLAN":result=_run_plan(db,job)
        elif job.job_type=="CREATIVE_PLAN":
            lmstudio_manager.restore_for_ai_stage("plan")
            result=_run_creative_plan(db,job)
        elif job.job_type=="MEDIA_INDEX":result=_run_media_index(db,job)
        elif job.job_type=="MEDIA":result=_run_media_stage(db,job)
        elif job.job_type=="MEDIA_SELECT_OR_GENERATE":
            result=media_worker.execute_media_job(db,job)
            if result.get("mode") in {"fixed_comfy_workflow","fixed_comfy_session","identity_still"}:
                job.status="WAITING_EXTERNAL"
                if result.get("mode")=="fixed_comfy_workflow":
                    job.result_json=json.dumps(result,ensure_ascii=False)
                # fixed_comfy_session persists progress incrementally inside media_worker.
                job.error=""
                db.commit()
                deferred=True
        elif job.job_type=="QUALITY":
            lmstudio_manager.restore_for_ai_stage("quality")
            result=_run_quality(db,job)
        elif job.job_type=="COPY":
            lmstudio_manager.restore_for_ai_stage("copy")
            result=_run_copy(db,job)
        elif job.job_type=="REVIEW":result=_run_review(db,job)
        else:raise RuntimeError(f"Nieobsługiwany job_type={job.job_type}")
        if not deferred:
            job_queue.finish(db,job,result)
        return {"deferred":deferred,**result}
    except Exception as exc:
        db.rollback()
        job_queue.fail(db,job,str(exc),terminal=isinstance(exc,TerminalJobError))
        raise
