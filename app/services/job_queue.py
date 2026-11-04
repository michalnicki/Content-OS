from __future__ import annotations
import json
from datetime import datetime, timedelta
from sqlalchemy import select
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

def claim_next(db:Session,workspace_id:str|None=None)->PipelineJob|None:
    now=datetime.utcnow()
    stmt=select(PipelineJob)
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==PipelineJob.profile_id).where(Profile.workspace_id==workspace_id)
    candidates=db.scalars(stmt.where(
        PipelineJob.status=="PENDING",
        (PipelineJob.not_before.is_(None)) | (PipelineJob.not_before<=now)
    ).order_by(PipelineJob.priority.asc(),PipelineJob.created_at.asc()).limit(100)).all()
    for job in candidates:
        blockers=db.scalar(select(PipelineJob.id).where(
            PipelineJob.session_id==job.session_id,
            PipelineJob.status!="DONE",
            (
                (PipelineJob.priority<job.priority)
                | ((PipelineJob.priority==job.priority) & (PipelineJob.id<job.id))
            )
        ).limit(1))
        if blockers:
            continue
        job.status="RUNNING";job.started_at=now;job.attempts+=1
        db.commit();db.refresh(job);return job
    return None

def finish(db:Session,job:PipelineJob,result:dict|None=None):
    job.status="DONE";job.result_json=json.dumps(result or {},ensure_ascii=False);job.error="";job.finished_at=datetime.utcnow()
    db.commit()

def fail(db:Session,job:PipelineJob,error:str,retry_delay_seconds:int=60):
    job.error=error[:4000]
    if job.attempts<job.max_attempts:
        job.status="PENDING";job.not_before=datetime.utcnow()+timedelta(seconds=retry_delay_seconds)
    else:
        job.status="FAILED";job.finished_at=datetime.utcnow()
    db.commit()

def refresh_session_status(db:Session,session:ContentSession):
    jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session.id)).all()
    if not jobs:return session
    statuses={j.status for j in jobs}
    if any(s=="FAILED" for s in statuses):
        session.status="ERROR"
    elif all(s=="DONE" for s in statuses):
        waiting=db.scalar(select(EditorialSlot.id).where(
            EditorialSlot.session_id==session.id,
            EditorialSlot.status=="WAITING_FOR_HUMAN"
        ).limit(1))
        session.status="WAITING_FOR_HUMAN" if waiting else "DONE"
        if not waiting: session.finished_at=datetime.utcnow()
    elif any(s in {"RUNNING","WAITING_EXTERNAL"} for s in statuses):
        session.status="RUNNING"
    else:
        session.status="QUEUED"
    db.commit();db.refresh(session);return session
