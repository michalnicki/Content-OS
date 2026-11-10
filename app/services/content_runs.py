"""Operator request contract over ContentSession; execution stays in job_runner."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, update, exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import ContentSession, EditorialSlot, PipelineJob, Profile, ReviewOption, SlotAsset
from . import workspace_scope, identities
from .production_artifacts import ProductionSpec

KIND = "content_run"
STAGES = [("strategy", "STRATEGY", 20), ("plan", "SESSION_PLAN", 30),
          ("creative", "CREATIVE_PLAN", 32), ("index", "MEDIA_INDEX", 35),
          ("media", "MEDIA", 40), ("quality", "QUALITY", 50),
          ("copy", "COPY", 60), ("review", "REVIEW", 70)]
ALLOWED_STAGES = {kind for _, kind, _ in STAGES} | {"MEDIA_SELECT_OR_GENERATE","ARTIFACT_PLAN"}


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_profile_ids: list[str] = Field(min_length=1, max_length=10)
    brief: str = Field(min_length=1, max_length=8000)
    target_count: int = Field(ge=1, le=20)
    horizon_days: int = Field(default=21, ge=1, le=90)
    start_date: date | None = None
    output_type: Literal["SOCIAL_POST_CANDIDATE","SCRIPT","STORYBOARD","SHOT_LIST","PHOTO_BRIEF","VIDEO_BRIEF","VOICEOVER","PRODUCTION_NOTES"] = "SOCIAL_POST_CANDIDATE"
    campaign_id: int | None = None
    production_spec: ProductionSpec | None = None
    request_key: str = Field(min_length=1, max_length=120)

    @field_validator('target_profile_ids',mode='before')
    @classmethod
    def targets(cls,value):
        if not isinstance(value,list) or any(not isinstance(pid,str) or not pid.strip() for pid in value):
            raise ValueError('Target profiles must be nonblank IDs')
        return sorted(set(pid.strip() for pid in value))

    @model_validator(mode="after")
    def nonempty(self):
        if not self.brief.strip() or not self.request_key.strip():
            raise ValueError("Brief and request_key must not be blank")
        return self


def _comparable(data):
    value={k:v for k,v in data.items() if k!='created_by' and not k.startswith('_')}
    value['target_profile_ids']=sorted(set(value['target_profile_ids']))
    if value.get('production_spec'):
        spec=dict(value['production_spec'])
        for key in ('identity_profile_id','identity_revision','identity_snapshot'):
            if spec.get(key) is None:spec.pop(key,None)
        if spec.get('identity_mode')=='PROFILE_DEFAULT':spec.pop('identity_mode')
        value['production_spec']=spec
    return value


def _new_execution(db,context,request,profile,contract,*,parent_id=None):
    row=ContentSession(profile_id=profile.id,request_key=request.request_key if parent_id is None else None,
        request_workspace_id=context.workspace_id if parent_id is None else None,parent_session_id=parent_id,
        kind=KIND,goal=request.brief,status='QUEUED',campaign_id=request.campaign_id,context_json=json.dumps(contract))
    db.add(row);db.flush()
    if request.output_type!='SOCIAL_POST_CANDIDATE':
        spec=(request.production_spec or ProductionSpec()).model_dump()
        contract['_identity_binding']=identities.bind(db,context.workspace_id,profile.id,spec)
        row.context_json=json.dumps(contract)
    elif request.production_spec and request.production_spec.identity_profile_id is not None:
        raise ValueError('Canonical identity selection is supported for production artifact outputs only')
    stages=STAGES if request.output_type=='SOCIAL_POST_CANDIDATE' else [('strategy','STRATEGY',20),('artifacts','ARTIFACT_PLAN',35)]
    for key,kind,priority in stages:
        db.add(PipelineJob(session_id=row.id,profile_id=profile.id,job_key=key,job_type=kind,priority=priority,max_attempts=3))
    return row


def create(db:Session,context,request:RunRequest)->ContentSession:
    from . import multi_profile
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    profiles=[workspace_scope.require_profile(db,context,pid) for pid in request.target_profile_ids]
    if any(not profile.active for profile in profiles):raise ValueError('Inactive target profile')
    if request.campaign_id is not None:
        campaign=workspace_scope.require_campaign(db,context,request.campaign_id)
        if len(profiles)>1 or campaign.profile_id!=profiles[0].id:raise ValueError('Campaign-scoped Content Runs require one owning target Profile')
    contract=request.model_dump(mode='json',exclude_none=True)
    contract.setdefault('start_date',None)
    if request.output_type!='SOCIAL_POST_CANDIDATE':contract['created_by']=context.user_id
    if contract.get('production_spec'):
        contract['production_spec'].pop('identity_snapshot',None);contract['production_spec'].pop('identity_revision',None)
    contract.update(workspace_id=context.workspace_id,approval_required=True)
    def existing():
        rows=db.scalars(select(ContentSession).join(Profile).where(Profile.workspace_id==context.workspace_id,
            ContentSession.request_key==request.request_key,ContentSession.parent_session_id.is_(None),
            ContentSession.kind.in_([KIND,multi_profile.GROUP]))).all()
        if len(rows)>1:raise ValueError('Legacy request_key is ambiguous within Workspace; use a new key')
        row=rows[0] if rows else None
        if row and _comparable(json.loads(row.context_json))!=_comparable(contract):raise ValueError('request_key already used for a different request')
        return row
    row=existing()
    if row:return row
    if request.production_spec is not None:
        from .production_artifacts import _validate
        for profile in profiles:_validate(db,context.workspace_id,profile.id,{},request.production_spec.model_dump())
    try:
        coordination=multi_profile.snapshot(db,context,request,profiles)
        contract['_coordination']=coordination
        if len(profiles)==1:
            row=_new_execution(db,context,request,profiles[0],contract)
        else:
            row=ContentSession(profile_id=profiles[0].id,request_workspace_id=context.workspace_id,
                request_key=request.request_key,kind=multi_profile.GROUP,goal=request.brief,status='QUEUED',context_json=json.dumps(contract))
            db.add(row);db.flush()
            # Consumers without outgoing calendar dependencies plan first; the coordinating
            # profile then sees their committed new work through its explicit permissions.
            order=sorted(profiles,key=lambda p:(len(coordination['profiles'][p.id]['calendar_context']),p.id))
            for profile in order:
                count=coordination['allocation'][profile.id]
                if not count:continue
                child_contract={**contract,'target_profile_ids':[profile.id],'target_count':count}
                child_contract.pop('_coordination')
                _new_execution(db,context,request,profile,child_contract,parent_id=row.id)
        db.commit()
        if row.kind==multi_profile.GROUP:multi_profile.refresh_group(db,row)
    except (ValueError,workspace_scope.TenantAccessDenied):db.rollback();raise
    except IntegrityError:
        db.rollback();row=existing()
        if not row:raise
    return row


def get(db: Session, context, run_id: int) -> ContentSession:
    row = workspace_scope.require_session(db, context, run_id)
    if row.kind not in {KIND,"content_run_group"}:
        raise ValueError("Not a Content Run")
    return row


def describe(db:Session,row:ContentSession)->dict:
    from . import multi_profile
    if row.kind==multi_profile.GROUP:return multi_profile.describe_group(db,row)
    value=_describe_execution(db,row)
    if row.parent_session_id and row.status in {'ERROR','CANCELLED'}:
        value['gap_count']=max(value['gap_count'],value['requested_count']-value['planned_count'])
        value['automation_complete']=True
        value['blocked_jobs']=[job['id'] for job in value['jobs'] if job['status']=='PENDING']
        value['current_stage']='BLOCKED' if row.status=='ERROR' else 'CANCELLED'
    data,entry,_=multi_profile.evidence(db,row)
    if data:
        selected=[dict(item,eligible_now=multi_profile.relationship_current(db,item['relationship'],value['workspace_id'])) for item in data['reuse_opportunities'] if item['target_profile_id']==row.profile_id]
        value.update(allocation={row.profile_id:value['requested_count']},coordination=entry,reuse_opportunities=selected,
            workload=data['workload'][row.profile_id],calendar_warnings=json.loads(row.plan_json or '{}').get('coordination_warnings',[]),
            per_profile=[dict(profile_id=row.profile_id,allocated=value['requested_count'],review_ready=value['review_ready'],gap_count=value['gap_count'])])
    return value


def _describe_execution(db: Session, row: ContentSession) -> dict:
    if row.kind=='content_run_group':
        from . import multi_profile
        return multi_profile.describe_group(db,row)
    request = json.loads(row.context_json)
    if request["output_type"]!="SOCIAL_POST_CANDIDATE":
        from ..models import ContentItem,ProductionArtifact
        artifacts=db.scalars(select(ProductionArtifact).join(ContentItem).where(ContentItem.session_id==row.id,ProductionArtifact.artifact_key=="initial").order_by(ProductionArtifact.id)).all()
        jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==row.id).order_by(PipelineJob.priority)).all()
        return dict(id=row.id,session_id=row.id,workspace_id=request["workspace_id"],target_profile_ids=request["target_profile_ids"],brief=row.goal,
            output_type=request["output_type"],status=row.status,current_stage=next((j.job_type for j in jobs if j.status not in {"DONE","CANCELLED"}),"HUMAN_PRODUCTION"),
            requested_count=request["target_count"],planned_count=len(artifacts),production_artifact_ids=[a.id for a in artifacts],
            identity_selection=request.get('_identity_binding'),
            artifact_count=len(artifacts),review_ready=0,gap_count=max(0,request["target_count"]-len(artifacts)),
            jobs=[dict(id=j.id,type=j.job_type,status=j.status) for j in jobs],errors=[dict(job_id=j.id,error=j.error) for j in jobs if j.error],
            created_at=row.created_at,updated_at=row.updated_at)
    slots = db.scalars(select(EditorialSlot).where(EditorialSlot.session_id == row.id)).all()
    jobs = db.scalars(select(PipelineJob).where(PipelineJob.session_id == row.id)
                      .order_by(PipelineJob.priority, PipelineJob.id)).all()
    ids = [s.id for s in slots]
    options = db.scalars(select(ReviewOption).where(ReviewOption.slot_id.in_(ids))).all()
    media = db.scalars(select(SlotAsset).where(SlotAsset.slot_id.in_(ids))).all()
    ready = {o.slot_id for o in options if o.caption.strip() and o.status in {"READY", "APPROVED"}}
    qa = {o.slot_id for o in options}
    gaps = [s for s in slots if s.status.endswith("_GAP")]
    planned_done=any(j.job_type=="SESSION_PLAN" and j.status=="DONE" for j in jobs)
    active = next((j for state in ("RUNNING", "WAITING_EXTERNAL", "PENDING", "FAILED") for j in jobs if j.status==state), None)
    if row.status=="ERROR":
        active=next((j for j in jobs if j.status=="FAILED"),active)
    from . import job_queue
    now=datetime.utcnow()
    slot_progress=[]
    by_key={j.job_key:j for j in jobs}
    for slot in slots:
        related=[j for j in jobs if json.loads(j.payload_json or "{}").get("slot_id")==slot.id or slot.id in json.loads(j.payload_json or "{}").get("slot_ids",[])]
        pending=[j for j in related if j.status not in job_queue.TERMINAL]
        running=next((j for j in pending if j.status=="RUNNING"),None)
        # Select the earliest unfinished predecessor, not its blocked Copy child.
        current=running or next(iter(pending),None)
        state="completed" if slot.id in ready or slot.status in {"APPROVED","SCHEDULED","PUBLISHED"} else "failed" if slot.status.endswith("_GAP") and not pending else "processing" if running else "waiting"
        reason=None
        blocked=[]
        retry_at=None
        if current and state not in {"completed","failed"}:
            dependency=by_key.get(json.loads(current.payload_json or "{}").get("depends_on"))
            if dependency and dependency.status not in job_queue.TERMINAL:
                reason="dependency"
                blocked=[dependency.id]
            elif current.not_before and current.not_before>now and job_queue.retryable(current):
                reason="retry_backoff"
                retry_at=current.not_before
            elif current.status=="WAITING_EXTERNAL":reason="external_comfy"
            elif current.status=="PENDING":reason="queued"
        if row.status in {"PAUSED","CANCELLED"}:reason=row.status.lower()
        slot_progress.append(dict(slot_id=slot.id,state=state,status=slot.status,
            current_stage=current.job_type if current else ("REVIEW" if state=="completed" else None),
            waiting_reason=reason,blocked_by=blocked,retry_at=retry_at,
            errors=[dict(job_id=j.id,error=j.error,retryable=job_queue.retryable(j),attempts=j.attempts,max_attempts=j.max_attempts,not_before=j.not_before,collection_failures=json.loads(j.result_json or "{}").get("collection_failures",0)) for j in related if j.error]))
    return dict(total_slots=len(slots),completed_slots=sum(s["state"]=="completed" for s in slot_progress),processing_slots=sum(s["state"]=="processing" for s in slot_progress),waiting_slots=sum(s["state"]=="waiting" for s in slot_progress),failed_slots=sum(s["state"]=="failed" for s in slot_progress),partially_failed=bool(any(s["state"]=="failed" for s in slot_progress) and ready),automation_complete=all(j.status in {"DONE","FAILED","CANCELLED"} for j in jobs),slots=slot_progress,id=row.id, session_id=row.id, workspace_id=request["workspace_id"],
                target_profile_ids=request["target_profile_ids"], brief=row.goal,
                output_type=request["output_type"], status=row.status,
                current_stage=active.job_type if active else "REVIEW",
                requested_count=request["target_count"], planned_count=len(slots),
                media_ready=len({a.slot_id for a in media if next(s.status for s in slots if s.id==a.slot_id) not in {"MEDIA_GAP","GENERATING","MEDIA_QUEUED"}}), qa_passed=len(qa),
                qa_failed=sum(s.status == "QUALITY_GAP" for s in slots),
                quality_gap=sum(s.status == "QUALITY_GAP" for s in slots),
                copy_ready=len(ready), review_ready=len(ready),
                gap_count=len(gaps) + (max(0, request["target_count"] - len(slots)) if planned_done else 0),
                failed_count=sum(j.status == "FAILED" for j in jobs),
                slot_ids=ids, review_ids=[o.id for o in options if o.caption.strip()],
                artifact_ids=sorted({a.asset_id for a in media}),
                gaps=[dict(slot_id=s.id, state=s.status) for s in gaps],
                errors=[dict(job_id=j.id, error=j.error) for j in jobs if j.error]
                + [dict(job_id=j.id, detail=e) for j in jobs for e in json.loads(j.result_json or "{}").get("errors",[])],
                jobs=[dict(id=j.id, type=j.job_type, status=j.status) for j in jobs],
                created_at=row.created_at, updated_at=row.updated_at)


def control(db: Session, row: ContentSession, action: str):
    from . import job_queue
    if row.kind=='content_run_group':
        from . import multi_profile
        return multi_profile.control_group(db,row,action)
    jobs = db.scalars(select(PipelineJob).where(PipelineJob.session_id == row.id)).all()
    # Controls are safe between stages. A running synchronous stage is never killed halfway.
    if any(j.status == "RUNNING" for j in jobs):
        raise ValueError("Stage is running; retry control after this stage completes")
    if action in {"pause", "cancel"}:
        changed=db.execute(update(ContentSession).where(
            ContentSession.id==row.id,
            ~exists().where(PipelineJob.session_id==row.id, PipelineJob.status=="RUNNING")
        ).values(status="PAUSED" if action=="pause" and row.status!="CANCELLED" else "CANCELLED")).rowcount
        if not changed:
            db.rollback()
            raise ValueError("Stage is running; retry control after this stage completes")
    if action == "resume":
        if row.status == "CANCELLED":
            raise ValueError("Cancelled runs cannot resume; create a new request")
        row.status = "QUEUED"
        db.commit()
        job_queue.refresh_session_status(db, row)
    elif action == "pause":
        if row.status != "CANCELLED":
            row.status = "PAUSED"
    elif action == "cancel":
        row.status = "CANCELLED"
        for job in jobs:
            if job.status in {"PENDING", "WAITING_EXTERNAL"}:
                job.status = "CANCELLED"
        # Keep all assets/options/posts, including already accepted work.
    db.commit()

    if row.parent_session_id:
        from . import multi_profile
        parent=db.get(ContentSession,row.parent_session_id)
        if parent:multi_profile.refresh_group(db,parent)


def recover(db: Session):
    """Called once at process startup, before the worker starts (single worker deployment)."""
    from . import job_queue
    jobs = db.scalars(select(PipelineJob).join(ContentSession).where(
        ContentSession.kind == KIND, PipelineJob.status == "RUNNING")).all()
    for job in jobs:
        mode = json.loads(job.payload_json or "{}").get("mode")
        if mode=='identity_still':
            from . import identity_stills
            receipt=identity_stills.progress(job)
            if receipt.get('prompt_id') or receipt.get('asset_id'):
                job.status='WAITING_EXTERNAL'
            elif receipt.get('phase') not in {'PREPARED','PROMPT_READY'}:
                job.status='FAILED';job.error='Ambiguous identity still submission: reconcile Comfy before any generation'
                slot=db.get(EditorialSlot,json.loads(job.payload_json)['slot_id'])
                if slot:slot.status='MEDIA_GAP'
            else:
                job.status='PENDING';job.not_before=None
        elif mode in {"fixed_comfy_session", "fixed_comfy_workflow"}:
            # A crash can fall between Comfy accepting a prompt and persisting its receipt.
            # Never re-submit that ambiguous generation automatically.
            progress=json.loads(job.result_json or "{}")
            expected=set(json.loads(job.payload_json or "{}").get("slot_ids") or [])
            recorded={b.get("slot_id") for b in progress.get("slot_batches",[]) if b.get("queued")}
            if expected and expected==recorded:
                job.status="WAITING_EXTERNAL"
                db.commit()
                continue
            job.status = "FAILED"
            job.error = "Generation interrupted: reconcile Comfy receipts before any new generation"
            payload=json.loads(job.payload_json or "{}")
            ids=payload.get("slot_ids") or [payload.get("slot_id")]
            for slot in db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==job.session_id, EditorialSlot.id.in_(ids))).all():
                slot.status="MEDIA_GAP"
        else:
            job.status = "PENDING"
            job.not_before = None
        db.commit()
    for row in db.scalars(select(ContentSession).where(ContentSession.kind.in_([KIND,'content_run_group']))).all():
        job_queue.refresh_session_status(db, row)
