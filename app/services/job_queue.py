from __future__ import annotations
import json
from datetime import datetime, timedelta
from sqlalchemy import select, update, or_
from sqlalchemy.orm import aliased
from sqlalchemy.orm import Session
from ..models import ContentSession, EditorialSlot, PipelineJob, Profile

TERMINAL={"DONE","FAILED","CANCELLED"}

def create_session(db:Session, profile_id:str, goal:str="", kind:str="editorial_cycle", context:dict|None=None,
                   campaign_id:int|None=None)->ContentSession:
    s=ContentSession(profile_id=profile_id,campaign_id=campaign_id,goal=goal,kind=kind,status="NEW",
                     context_json=json.dumps(context or {},ensure_ascii=False))
    db.add(s);db.commit();db.refresh(s);return s

def enqueue(db:Session, session:ContentSession, job_key:str, job_type:str, payload:dict|None=None,
            priority:int=100, max_attempts:int=3, not_before:datetime|None=None)->PipelineJob:
    existing=db.scalar(select(PipelineJob).where(PipelineJob.session_id==session.id,PipelineJob.job_key==job_key))
    if existing:return existing
    job=PipelineJob(session_id=session.id,profile_id=session.profile_id,job_key=job_key,job_type=job_type,
                    priority=priority,max_attempts=max_attempts,payload_json=json.dumps(payload or {},ensure_ascii=False),
                    not_before=not_before)
    db.add(job);db.commit();db.refresh(job);return job

def claim_next(db:Session,workspace_id:str|None=None,operator_only:bool=False)->PipelineJob|None:
    now=datetime.utcnow()
    stmt=select(PipelineJob)
    if operator_only:
        stmt=stmt.join(ContentSession).where(ContentSession.kind=="content_run")
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==PipelineJob.profile_id).where(Profile.workspace_id==workspace_id)
    candidates=db.scalars(stmt.where(
        PipelineJob.status=="PENDING",
        (PipelineJob.not_before.is_(None)) | (PipelineJob.not_before<=now)
    ).order_by(PipelineJob.priority.asc(),PipelineJob.created_at.asc()).limit(100)).all()
    waiting=db.scalars(select(PipelineJob).where(PipelineJob.status=='WAITING_EXTERNAL',PipelineJob.job_type=='MEDIA_SELECT_OR_GENERATE')).all()
    def mode_of(job):
        try:value=json.loads(job.payload_json or '{}')
        except (ValueError,TypeError):return None
        return value.get('mode') if isinstance(value,dict) else None
    waiting_modes=[mode_of(j) for j in waiting]
    for job in candidates:
        candidate_mode=mode_of(job) if job.job_type=='MEDIA_SELECT_OR_GENERATE' else None
        # E3 shares the existing single local GPU, including across production sessions.
        # Only GPU-producing media jobs are serialized here. An identity still waiting
        # on Comfy must not stall unrelated Strategy/Quality/Copy/background work.
        local_gpu_modes={'identity_still','fixed_comfy_session','fixed_comfy_workflow'}
        if job.job_type=='MEDIA_SELECT_OR_GENERATE' and (
            (candidate_mode in local_gpu_modes and 'identity_still' in waiting_modes)
            or (candidate_mode=='identity_still' and any(m in {'fixed_comfy_session','fixed_comfy_workflow'} for m in waiting_modes))
        ):
            continue
        session=db.get(ContentSession,job.session_id)
        if session.status in {"PAUSED", "CANCELLED"}:
            continue
        if session.parent_session_id:
            parent=db.get(ContentSession,session.parent_session_id)
            if not parent or parent.status in {'PAUSED','CANCELLED'}:continue
        try:
            payload=json.loads(job.payload_json or "{}")
        except (ValueError,TypeError):
            payload={}  # Let the runner record an explicit terminal contract error.
        if not isinstance(payload,dict):payload={}
        if session.kind=="content_run" and "depends_on" in payload:
            dependency=db.scalar(select(PipelineJob).where(PipelineJob.session_id==session.id,PipelineJob.job_key==payload["depends_on"]))
            if not dependency or dependency.status not in TERMINAL:
                continue
            blockers=None
        else:
            blockers=db.scalar(select(PipelineJob.id).where(
                PipelineJob.session_id==job.session_id,
                PipelineJob.status.notin_(["DONE", "FAILED"] if session.kind=="content_run" and job.priority>=40 else ["DONE"]),
                ((PipelineJob.priority<job.priority)
                 | ((PipelineJob.priority==job.priority) & (PipelineJob.id<job.id)))
            ).limit(1))
        if session.kind=="content_run" and job.job_type=="MEDIA_SELECT_OR_GENERATE":
            blockers=db.scalar(select(PipelineJob.id).where(PipelineJob.session_id==session.id,
                PipelineJob.id!=job.id, PipelineJob.status.notin_(["DONE","FAILED"]),
                ((PipelineJob.priority<40) | (PipelineJob.job_type=="MEDIA") | (PipelineJob.status=="RUNNING")
                 | ((PipelineJob.status=="WAITING_EXTERNAL") if payload.get("mode") in {"fixed_comfy_session","fixed_comfy_workflow"} else False))
            ).limit(1))
        critical_failure=db.scalar(select(PipelineJob.id).where(
            PipelineJob.session_id==job.session_id, PipelineJob.priority<40, PipelineJob.status=="FAILED").limit(1))
        if blockers or critical_failure:
            continue
        parent_alias=aliased(ContentSession)
        claimed=db.execute(update(PipelineJob).where(PipelineJob.id==job.id, PipelineJob.status=="PENDING",
            PipelineJob.session_id.in_(select(ContentSession.id).where(ContentSession.status.notin_(["PAUSED","CANCELLED"]),
                or_(ContentSession.parent_session_id.is_(None),ContentSession.parent_session_id.in_(select(parent_alias.id).where(parent_alias.status.notin_(['PAUSED','CANCELLED']))))))).values(
            status="RUNNING", started_at=now, attempts=PipelineJob.attempts+1)).rowcount
        if claimed and session.kind=="content_run":
            session.status="RUNNING"
        db.commit()
        if claimed:
            db.refresh(job);return job
    return None

def finish(db:Session,job:PipelineJob,result:dict|None=None):
    job.status="DONE";job.result_json=json.dumps(result or {},ensure_ascii=False);job.error="";job.finished_at=datetime.utcnow()
    db.commit()

def fail(db:Session,job:PipelineJob,error:str,retry_delay_seconds:int=60,terminal:bool=False):
    job.error=error[:4000]
    session=db.get(ContentSession,job.session_id)
    try:
        payload=json.loads(job.payload_json or "{}")
    except (ValueError,TypeError):
        payload={};terminal=True
    if not isinstance(payload,dict):payload={};terminal=True
    progress={}
    if payload.get('mode')=='identity_still':
        try:progress=json.loads(job.result_json or '{}')
        except (ValueError,TypeError):terminal=True
        if not isinstance(progress,dict):progress={};terminal=True
    identity_ambiguous=payload.get('mode')=='identity_still' and progress.get('phase') in {'SUBMITTING','UNKNOWN','SUBMITTED','ASSET_COMMITTED'}
    ambiguous_generation=session.kind=="content_run" and (payload.get("mode") in {"fixed_comfy_session","fixed_comfy_workflow"} or identity_ambiguous)
    if job.attempts<job.max_attempts and not ambiguous_generation and not terminal:
        job.status="PENDING";job.not_before=datetime.utcnow()+timedelta(seconds=min(3600,retry_delay_seconds*2**max(0,job.attempts-1)))
    else:
        job.status="FAILED";job.finished_at=datetime.utcnow()
    if job.status=="FAILED" and session.kind=="content_run":
        stages={"MEDIA": ("MEDIA_GAP", {"PLANNED","MEDIA_QUEUED"}),
                "QUALITY": ("QUALITY_GAP", {"MEDIA_SELECTED","GENERATED"}),
                "COPY": ("COPY_GAP", {"QUALITY_READY"})}
        if job.job_type=="MEDIA_SELECT_OR_GENERATE":
            ids=payload.get("slot_ids") or [payload.get("slot_id")]
            for slot in db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id, EditorialSlot.id.in_(ids))).all():
                if slot.status not in {"GENERATED","WAITING_FOR_HUMAN","APPROVED","SCHEDULED","PUBLISHED"}:
                    slot.status="MEDIA_GAP"
        elif job.job_type in stages:
            gap,states=stages[job.job_type]
            for slot in db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id, EditorialSlot.status.in_(states),
                *([EditorialSlot.id==payload["slot_id"]] if "depends_on" in payload else []) )).all():
                slot.status=gap
    db.commit()

def retryable(job:PipelineJob)->bool:
    if job.status in TERMINAL:
        return False
    if job.status=="WAITING_EXTERNAL":
        return int(json.loads(job.result_json or "{}").get("collection_failures",0))<3
    return (job.status=="RUNNING" and job.attempts<=job.max_attempts) or (job.status=="PENDING" and job.attempts<job.max_attempts)


def refresh_session_status(db:Session,session:ContentSession):
    from . import multi_profile
    if session.kind==multi_profile.GROUP:return multi_profile.refresh_group(db,session)
    result=_refresh_session_status(db,session)
    if session.parent_session_id:
        parent=db.get(ContentSession,session.parent_session_id)
        if parent:multi_profile.refresh_group(db,parent)
    return result


def _refresh_session_status(db:Session,session:ContentSession):
    if session.status in {"PAUSED", "CANCELLED"}:
        return session
    from . import production_artifacts
    production_artifacts.sync_review(db,session.id)
    jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session.id)).all()
    if not jobs:return session
    statuses={j.status for j in jobs}
    if session.kind=="content_run" and json.loads(session.context_json).get("output_type") not in {None,"SOCIAL_POST_CANDIDATE"}:
        session.status="ERROR" if "FAILED" in statuses else "WAITING_FOR_HUMAN" if statuses=={"DONE"} else "RUNNING" if "RUNNING" in statuses else "QUEUED"
        db.commit();return session
    if session.kind=="content_run" and all(s in TERMINAL for s in statuses):
        slots=db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id)).all()
        has_gaps=any(j.status=="FAILED" for j in jobs) or any(s.status.endswith("_GAP") for s in slots) or len(slots)<json.loads(session.context_json)["target_count"]
        session.status="WAITING_FOR_HUMAN" if any(s.status=="WAITING_FOR_HUMAN" for s in slots) else ("COMPLETED_WITH_GAPS" if has_gaps else "DONE")
        if session.finished_at is None:session.finished_at=datetime.utcnow()
        db.commit();return session
    if any(j.status=="FAILED" and (session.kind!="content_run" or j.priority<40) for j in jobs):
        session.status="ERROR"
    elif all(s=="DONE" for s in statuses):
        waiting=db.scalar(select(EditorialSlot.id).where(
            EditorialSlot.session_id==session.id,
            EditorialSlot.status=="WAITING_FOR_HUMAN"
        ).limit(1))
        session.status="WAITING_FOR_HUMAN" if waiting else "DONE"
        if not waiting: session.finished_at=datetime.utcnow()
    elif session.kind=="content_run" and "RUNNING" in statuses:
        session.status="RUNNING"
    elif session.kind=="content_run" and "WAITING_EXTERNAL" in statuses:
        session.status="WAITING_EXTERNAL"
    elif any(s in {"RUNNING","WAITING_EXTERNAL"} for s in statuses):
        session.status="RUNNING"
    else:
        session.status="QUEUED"
    db.commit();db.refresh(session);return session
