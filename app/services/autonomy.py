from __future__ import annotations
import json
import os
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ContentSession, EditorialSlot, PipelineJob, Profile, ProfilePolicy
from ..research import collect_research
from ..research.topics import build_topics
from ..research.synthesizer import synthesize
from . import comfy_collector, comfyui_api, job_queue, job_runner, library_indexer, performance_ingest, theme_classifier, profile_policy, lmstudio_manager
from .time_utils import local_now, utc_now

DEFAULT_STAGES=[
    ("research","RESEARCH",10),
    ("strategy","STRATEGY",20),
    ("plan","SESSION_PLAN",30),
    ("creative","CREATIVE_PLAN",32),
    ("index","MEDIA_INDEX",35),
    ("media","MEDIA",40),
    ("quality","QUALITY",50),
    ("copy","COPY",60),
    ("review","REVIEW",70),
]

def enabled()->bool:
    return os.getenv("CONTENT_OS_AUTONOMY_ENABLED","").strip().lower() in {"1","true","yes"}

def _profile_scope(db:Session,workspace_id:str|None=None)->list[Profile]:
    raw=os.getenv("CONTENT_OS_AUTONOMY_PROFILES","").strip()
    stmt=select(Profile).where(Profile.active.is_(True))
    if workspace_id:
        stmt=stmt.where(Profile.workspace_id==workspace_id)
    stmt=stmt.order_by(Profile.created_at)
    profiles=db.scalars(stmt).all()
    if raw and raw!="*":
        allowed={x.strip() for x in raw.split(",") if x.strip()}
        return [p for p in profiles if p.id in allowed]
    enabled_ids=set(db.scalars(select(ProfilePolicy.profile_id).where(
        ProfilePolicy.autonomy_enabled.is_(True)
    )).all())
    return [p for p in profiles if p.id in enabled_ids]

def create_cycle(db:Session,profile_id:str,goal:str="Autonomous rolling editorial cycle")->ContentSession:
    session=job_queue.create_session(db,profile_id,goal=goal,kind="editorial_cycle",context={"autonomous":True})
    for key,kind,priority in DEFAULT_STAGES:
        job_queue.enqueue(db,session,key,kind,priority=priority,max_attempts=3)
    session.status="QUEUED";db.commit();db.refresh(session)
    return session

def _coverage_days(db:Session,profile_id:str)->int:
    policy=profile_policy.get(db,profile_id)
    timezone_name=(policy.audience_timezone or policy.timezone) if policy else None
    now=local_now(timezone_name)
    last=db.scalar(select(EditorialSlot.scheduled_for).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.scheduled_for>=now,
        EditorialSlot.status.notin_(["REVIEW_REJECTED","ERROR","CANCELLED"])
    ).order_by(EditorialSlot.scheduled_for.desc()).limit(1))
    if not last:return 0
    return max(0,(last-now).days)

def ensure_replenishment(db:Session,dry_run:bool=False,workspace_id:str|None=None)->dict:
    if not enabled():
        return {"enabled":False,"created":[]}
    minimum=max(7,int(os.getenv("CONTENT_OS_MIN_CALENDAR_DAYS","21") or "21"))
    cooldown=max(15,int(os.getenv("CONTENT_OS_REPLENISH_COOLDOWN_MINUTES","120") or "120"))
    created=[];status=[]
    now=utc_now()
    for profile in _profile_scope(db,workspace_id):
        coverage=_coverage_days(db,profile.id)
        latest=db.scalar(select(ContentSession).where(
            ContentSession.profile_id==profile.id
        ).order_by(ContentSession.created_at.desc()).limit(1))
        recent=bool(latest and latest.created_at>=now-timedelta(minutes=cooldown))
        active=db.scalar(select(ContentSession.id).where(
            ContentSession.profile_id==profile.id,
            ContentSession.status.in_(["NEW","QUEUED","RUNNING","STRATEGY_READY","PLANNED"])
        ).limit(1))
        if coverage<minimum and not active and not recent and not dry_run:
            session=create_cycle(db,profile.id)
            created.append(session.id)
        status.append({"profile_id":profile.id,"coverage_days":coverage,"active":bool(active),"recent_cycle":recent})
    return {"enabled":True,"minimum_days":minimum,"created":created,"profiles":status,"dry_run":dry_run}

def collect_external(db:Session,limit:int=4,workspace_id:str|None=None,operator_only:bool=False)->dict:
    stmt=select(PipelineJob).join(ContentSession).where(ContentSession.status.notin_(["PAUSED", "CANCELLED"]))
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==PipelineJob.profile_id).where(Profile.workspace_id==workspace_id)
    if operator_only:
        stmt=stmt.where(ContentSession.kind=="content_run")
    jobs=db.scalars(stmt.where(
        PipelineJob.status=="WAITING_EXTERNAL",
        (PipelineJob.not_before.is_(None)) | (PipelineJob.not_before<=datetime.utcnow()),
        PipelineJob.job_type=="MEDIA_SELECT_OR_GENERATE"
    ).order_by(PipelineJob.updated_at).limit(limit)).all()
    completed=[];pending=[];errors=[]
    for job in jobs:
        try:
            old={}
            try:old=json.loads(job.result_json or "{}")
            except Exception:pass
            from . import identity_stills
            if json.loads(job.payload_json or '{}').get('mode')=='identity_still':
                result=identity_stills.collect(db,job)
                old=json.loads(job.result_json)
            else:result=comfy_collector.collect_generated_assets(db,job)
            if result.get("ready_for_quality"):
                other_media=db.scalar(select(PipelineJob.id).where(
                    PipelineJob.session_id==job.session_id,
                    PipelineJob.job_type=="MEDIA_SELECT_OR_GENERATE",
                    PipelineJob.id!=job.id,
                    PipelineJob.status.in_(["PENDING","RUNNING","WAITING_EXTERNAL"])
                ).limit(1))
                handoff={
                    "comfy_free":comfyui_api.free_memory(unload_models=True,free_cache=True)
                }
                handoff["next_stage"]="plan" if other_media else "quality"
                handoff["lmstudio_restore"]=lmstudio_manager.restore_for_ai_stage(handoff["next_stage"])
                job_queue.finish(db,job,{"generation":old,"collection":result,"gpu_handoff":handoff})
                completed.append(job.id)
            elif result.get("errors") and not result.get("pending_prompt_ids"):
                raise RuntimeError(json.dumps(result["errors"],ensure_ascii=False))
            else:
                pending.append(job.id)
        except Exception as exc:
            db.rollback()
            progress=json.loads(job.result_json or "{}")
            failures=int(progress.get("collection_failures",0))+1
            progress["collection_failures"]=failures
            job.result_json=json.dumps(progress,ensure_ascii=False)
            job.error=f"Collection error ({failures}/3): {exc}"
            if failures>=3:
                job_queue.fail(db,job,job.error,terminal=True)
            else:
                job.not_before=datetime.utcnow()+timedelta(seconds=60*2**(failures-1))
                db.commit()
            errors.append({"job_id":job.id,"error":str(exc)})
    return {"completed":completed,"pending":pending,"errors":errors}


def refresh_intelligence(db:Session,workspace_id:str|None=None)->dict:
    results=[]
    for profile in _profile_scope(db,workspace_id):
        perf={"instagram":{},"facebook":{}}
        try:
            perf["instagram"]=performance_ingest.ingest_instagram_performance(db,profile.id,50)
        except Exception as exc:
            perf["instagram"]={"error":str(exc)}
        try:
            perf["facebook"]=performance_ingest.ingest_facebook_performance(db,profile.id,50)
        except Exception as exc:
            perf["facebook"]={"error":str(exc)}
        try:
            classification=theme_classifier.classify_recent(db,profile.id,60)
        except Exception as exc:
            classification={"error":str(exc)}
        try:
            policy=profile_policy.get(db,profile.id)
            region=policy.region if policy else "PL"
            topics=build_topics(db,profile,12)
            research=collect_research(db,profile.id,topics,region,20)
            try:
                synthesis=synthesize(db,profile.id,12)
            except Exception as synth_exc:
                synthesis={"error":str(synth_exc)}
        except Exception as exc:
            topics=[]
            research={"error":str(exc)}
            synthesis={"error":str(exc)}
        results.append({"profile_id":profile.id,"performance":perf,"classification":classification,"topics":topics,"research":research,"synthesis":synthesis})
    return {"profiles":results}

def maintenance_index(db:Session,workspace_id:str|None=None)->dict|None:
    if os.getenv("CONTENT_OS_BACKGROUND_INDEX_ENABLED","true").strip().lower() not in {"1","true","yes"}:
        return None
    if not os.getenv("CONTENT_OS_VISION_MODEL","").strip():
        return None
    batch=max(1,int(os.getenv("CONTENT_OS_MAINTENANCE_INDEX_BATCH","8") or "8"))
    stmt=select(Profile).where(Profile.active.is_(True)).order_by(Profile.created_at)
    if workspace_id:
        stmt=stmt.where(Profile.workspace_id==workspace_id)
    for profile in db.scalars(stmt).all():
        state=library_indexer.progress(db,profile.id)
        if not state.get("remaining"):
            continue
        lmstudio_manager.restore_for_ai_stage("quality")
        result=library_indexer.process_batch(db,profile.id,batch)
        if result.get("processed") or result.get("errors"):
            return result
    return None

def tick(db:Session,workspace_id:str|None=None,operator_only:bool=False)->dict:
    external=collect_external(db,workspace_id=workspace_id,operator_only=operator_only)
    job=job_queue.claim_next(db,workspace_id=workspace_id,operator_only=operator_only)
    ran=None
    maintenance=None
    if job:
        try:
            ran={"job_id":job.id,"type":job.job_type,"result":job_runner.run_job(db,job)}
        except Exception as exc:
            ran={"job_id":job.id,"type":job.job_type,"error":str(exc)}
        session=db.get(ContentSession,job.session_id)
        if session:job_queue.refresh_session_status(db,session)
    elif not external.get("pending"):
        maintenance=maintenance_index(db,workspace_id=workspace_id)
    return {"external":external,"ran":ran,"maintenance":maintenance}
