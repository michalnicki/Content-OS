"""Production history under ContentItem; execution uses the existing PipelineJob worker."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import (ArtifactAsset, ArtifactEvent, Asset, Campaign, ContentItem, ContentSession,
                      EditorialSlot, PipelineJob, ProductionArtifact, Profile, SlotAsset)
from . import workspace_scope, identities
from .job_errors import TerminalJobError

ArtifactType = Literal['SCRIPT','STORYBOARD','SHOT_LIST','PHOTO_BRIEF','VIDEO_BRIEF','VOICEOVER',
                       'PRODUCTION_NOTES','RAW_MEDIA','EDITED_MEDIA','FINAL_MEDIA']
TEXT_TYPES={'SCRIPT','STORYBOARD','SHOT_LIST','PHOTO_BRIEF','VIDEO_BRIEF','VOICEOVER','PRODUCTION_NOTES'}
TRANSITIONS={
    'IDEA':{'DRAFT','CANCELLED'}, 'DRAFT':{'READY_FOR_APPROVAL','CANCELLED'},
    'READY_FOR_APPROVAL':{'APPROVED','DRAFT','REJECTED'}, 'APPROVED':{'TO_PRODUCE'},
    'TO_PRODUCE':{'IN_PRODUCTION','MEDIA_RECEIVED','BLOCKED','CANCELLED'},
    'IN_PRODUCTION':{'MEDIA_RECEIVED','BLOCKED','CANCELLED'},
    'MEDIA_RECEIVED':{'EDITING','READY_FOR_REVIEW','BLOCKED'},
    'EDITING':{'READY_FOR_REVIEW','BLOCKED'}, 'BLOCKED':{'DRAFT','TO_PRODUCE','EDITING','CANCELLED'},
    'READY_FOR_REVIEW':set(), 'QA_PENDING':set(), 'REVIEW':set(), 'REJECTED':set(),'CANCELLED':set(),
}


class ShotSpec(BaseModel):
    model_config=ConfigDict(extra='forbid')
    shot_number:int=Field(ge=1)
    subject:str=Field(min_length=1,max_length=1500)
    action:str=''
    start_state:str=''
    end_state:str=''
    framing:str=''
    camera_motion:str=''
    lighting:str=''
    duration:float|None=Field(default=None,gt=0,le=600)
    dialogue_vo:str=''
    audio:str=''
    identity:str|None=None
    source_mode:str='HUMAN_RECORD'
    reference_asset_ids:list[int]=Field(default_factory=list,max_length=20)


class ProductionSpec(BaseModel):
    model_config=ConfigDict(extra='forbid')
    identity_ref:dict|None=None  # Preserved legacy metadata; never resolved as authorization.
    identity_profile_id:int|None=Field(default=None,gt=0)
    identity_mode:identities.SelectionMode='PROFILE_DEFAULT'
    identity_revision:int|None=None  # Output snapshot fields; never trusted as client authorization.
    identity_snapshot:dict|None=None
    production_mode:str='HUMAN_RECORD'
    renderer:str|None=None
    renderer_version:str|None=None
    voice_ref:str|None=None
    reference_asset_ids:list[int]=Field(default_factory=list,max_length=20)
    character_replacement:bool=False


class ArtifactCreate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    profile_id:str
    artifact_key:str=Field(min_length=1,max_length=120)
    artifact_type:ArtifactType
    title:str=Field(min_length=1,max_length=250)
    content_item_id:int|None=None
    campaign_id:int|None=None
    parent_id:int|None=None
    payload:dict=Field(default_factory=dict)
    production_spec:ProductionSpec=Field(default_factory=ProductionSpec)


class ArtifactEdit(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision:int=Field(ge=1)
    title:str=Field(min_length=1,max_length=250)
    payload:dict
    production_spec:ProductionSpec=Field(default_factory=ProductionSpec)


class ArtifactTransition(BaseModel):
    model_config=ConfigDict(extra='forbid')
    status:str
    revision:int=Field(ge=1)
    blocker:str=Field(default='',max_length=2000)


def get(db:Session,context,artifact_id:int)->ProductionArtifact:
    row=db.scalar(select(ProductionArtifact).join(Profile,Profile.id==ProductionArtifact.profile_id).where(
        ProductionArtifact.id==artifact_id,ProductionArtifact.workspace_id==context.workspace_id,
        Profile.workspace_id==context.workspace_id))
    if not row:raise workspace_scope.TenantAccessDenied('Artifact not found in active workspace')
    return row


def _validate(db,workspace_id,profile_id,payload,spec):
    if spec.get('identity_ref') and spec['identity_ref'].get('workspace_id')!=workspace_id:
        raise ValueError('Identity reference must explicitly belong to the active workspace; identity remains unresolved')
    refs=list(spec.get('reference_asset_ids') or [])
    shots=payload.get("shots",[])
    if not isinstance(shots,list):raise ValueError("shots must be a structured list")
    for shot in shots:
        data=ShotSpec.model_validate(shot)
        refs.extend(data.reference_asset_ids)
    for aid in refs:
        asset=db.get(Asset,aid)
        if not asset or asset.profile_id!=profile_id:
            raise workspace_scope.TenantAccessDenied('Reference asset outside artifact profile')


def _event(db,row,actor,action,detail=None):
    db.add(ArtifactEvent(artifact_id=row.id,actor_id=actor,action=action,revision=row.revision,
                         detail_json=json.dumps(detail or {},ensure_ascii=False)))


def serialize(db,row):
    item=db.get(ContentItem,row.content_item_id)
    links=db.scalars(select(ArtifactAsset).where(ArtifactAsset.artifact_id==row.id)).all()
    assets=[db.get(Asset,link.asset_id) for link in links]
    slot=db.get(EditorialSlot,row.slot_id) if row.slot_id else None
    profile=db.get(Profile,row.profile_id)
    from . import identity_stills
    return dict(**identity_stills.describe(db,row),id=row.id,workspace_id=row.workspace_id,profile_id=row.profile_id,profile_name=profile.name,
        content_item_id=row.content_item_id,campaign_id=item.campaign_id,session_id=item.session_id,
        parent_id=row.parent_id,slot_id=row.slot_id,artifact_key=row.artifact_key,artifact_type=row.artifact_type,
        title=row.title,payload=json.loads(row.payload_json),production_spec=json.loads(row.production_spec_json),
        identity=identities.summary(db,row),identity_profile_id=row.identity_profile_id,identity_revision=row.identity_revision,
        status=row.status,blocker=row.blocker,revision=row.revision,origin=row.origin,created_by=row.created_by,
        created_at=row.created_at,updated_at=row.updated_at,allowed_transitions=sorted(({"CANCELLED"} if row.status=="BLOCKED" else set()) if row.slot_id else TRANSITIONS.get(row.status,set())),
        assets=[dict(id=a.id,filename=a.filename,source=a.source,media_type=a.media_type) for a in assets if a],
        review_status=slot.status if slot else None,post_id=slot.post_id if slot else None)


def create(db,context,request:ArtifactCreate):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    profile=workspace_scope.require_profile(db,context,request.profile_id)
    spec=request.production_spec.model_dump()
    _validate(db,context.workspace_id,profile.id,request.payload,spec)
    parent=get(db,context,request.parent_id) if request.parent_id else None
    if parent and parent.profile_id!=profile.id:raise ValueError('Parent must belong to the same profile')
    item_id=request.content_item_id or (parent.content_item_id if parent else None)
    if item_id:
        item=db.get(ContentItem,item_id)
        if not item or item.workspace_id!=context.workspace_id or item.profile_id!=profile.id:
            raise workspace_scope.TenantAccessDenied('ContentItem outside active profile/workspace')
        if parent and parent.content_item_id!=item.id:raise ValueError('Child must retain parent ContentItem')
        if request.campaign_id and item.campaign_id!=request.campaign_id:raise ValueError('Campaign mismatch')
    else:
        if request.campaign_id:
            campaign=workspace_scope.require_campaign(db,context,request.campaign_id)
            if campaign.profile_id!=profile.id:raise ValueError('Campaign belongs to a different profile')
        item=db.scalar(select(ContentItem).where(ContentItem.profile_id==profile.id,ContentItem.item_key=='operator-'+request.artifact_key))
        if not item:
            item=ContentItem(workspace_id=context.workspace_id,profile_id=profile.id,campaign_id=request.campaign_id,
                             item_key='operator-'+request.artifact_key,title=request.title)
            db.add(item);db.flush()
    existing=db.scalar(select(ProductionArtifact).where(ProductionArtifact.content_item_id==item.id,ProductionArtifact.artifact_key==request.artifact_key))
    if existing:
        if spec.get('identity_profile_id') is not None and spec['identity_profile_id']!=existing.identity_profile_id:
            raise ValueError('Artifact key reused for a different identity; edit the draft explicitly')
        if spec.get('identity_mode')=='NONE' and existing.identity_profile_id is not None:
            raise ValueError('Artifact key reused with a different identity selection')
        if existing.artifact_type!=request.artifact_type or existing.parent_id!=(parent.id if parent else None):
            raise ValueError('Artifact key reused for a different type/lineage')
        return existing
    if parent and 'production_spec' not in request.model_fields_set:
        spec=json.loads(parent.production_spec_json)
    row=ProductionArtifact(workspace_id=context.workspace_id,profile_id=profile.id,content_item_id=item.id,
        parent_id=parent.id if parent else None,artifact_key=request.artifact_key,artifact_type=request.artifact_type,
        title=request.title,payload_json=json.dumps(request.payload,ensure_ascii=False),production_spec_json=json.dumps(spec),
        status='DRAFT',origin='operator',created_by=context.user_id)
    # Acquire the write transaction before resolving a new canonical selection.
    db.add(row);db.flush()
    try:spec=identities.bind(db,context.workspace_id,profile.id,spec)
    except (ValueError,workspace_scope.TenantAccessDenied):db.rollback();raise
    row.production_spec_json=json.dumps(spec)
    row.identity_profile_id=spec.get('identity_profile_id');row.identity_revision=spec.get('identity_revision')
    _event(db,row,context.user_id,'CREATE',{**request.model_dump(mode='json'),'production_spec':spec})
    db.commit();return row


def _claim(db,row,revision):
    changed=db.execute(update(ProductionArtifact).where(ProductionArtifact.id==row.id,ProductionArtifact.revision==revision)
                       .values(revision=ProductionArtifact.revision+1)).rowcount
    if changed!=1:db.rollback();raise ValueError('Artifact changed; refresh its revision')
    db.refresh(row)


def edit(db,context,row,request:ArtifactEdit):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    if row.slot_id or row.status not in {'IDEA','DRAFT'}:raise ValueError('Derive a child revision instead of overwriting approved work')
    spec=request.production_spec.model_dump()
    previous=json.loads(row.production_spec_json)
    _validate(db,row.workspace_id,row.profile_id,request.payload,spec)
    claimed=False
    selection_fields={'identity_profile_id','identity_mode'} & request.production_spec.model_fields_set
    if not selection_fields or (spec.get('identity_profile_id')==row.identity_profile_id and spec.get('identity_mode')==previous.get('identity_mode','PROFILE_DEFAULT')):
        for key in ('identity_profile_id','identity_revision','identity_snapshot','identity_mode'):
            if key in previous:spec[key]=previous[key]
            else:spec.pop(key,None)
    else:
        _claim(db,row,request.revision);claimed=True
        try:spec=identities.bind(db,row.workspace_id,row.profile_id,spec)
        except (ValueError,workspace_scope.TenantAccessDenied):db.rollback();raise
    if (row.title,json.loads(row.payload_json),previous)==(request.title,request.payload,spec):
        if claimed:db.rollback()
        return row
    if not claimed:_claim(db,row,request.revision)
    row.title=request.title;row.payload_json=json.dumps(request.payload,ensure_ascii=False)
    row.production_spec_json=json.dumps(spec)
    row.identity_profile_id=spec.get('identity_profile_id');row.identity_revision=spec.get('identity_revision')
    _event(db,row,context.user_id,'EDIT',{**request.model_dump(mode='json'),'production_spec':spec});db.commit();return row


def transition(db,context,row,request:ArtifactTransition):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    if request.status==row.status:return row
    if row.slot_id and request.status!='CANCELLED':raise ValueError('Derive a new final revision to retry or replace reviewed media')
    if request.status not in TRANSITIONS.get(row.status,set()):raise ValueError('Invalid artifact lifecycle transition')
    text=json.loads(row.payload_json).get('text')
    if request.status=='READY_FOR_APPROVAL' and row.artifact_type in TEXT_TYPES and (not isinstance(text,str) or not text.strip()):
        raise ValueError('Artifact has no usable content')
    if request.status in {'MEDIA_RECEIVED','READY_FOR_REVIEW'} and not db.scalar(select(ArtifactAsset.asset_id).where(ArtifactAsset.artifact_id==row.id)):
        raise ValueError('Attach actual media first; file presence is not approval or QA')
    if request.status=='READY_FOR_REVIEW' and row.artifact_type!='FINAL_MEDIA':raise ValueError('Derive a FINAL_MEDIA artifact first')
    if request.status=='BLOCKED' and not request.blocker.strip():raise ValueError('Explain the blocker')
    before=row.status;_claim(db,row,request.revision)
    try:
        if request.status not in {'DRAFT','BLOCKED','REJECTED','CANCELLED'}:
            identities.check_binding(db,row.workspace_id,row.profile_id,json.loads(row.production_spec_json))
    except (ValueError,workspace_scope.TenantAccessDenied):db.rollback();raise
    row.status=request.status;row.blocker=request.blocker if request.status=='BLOCKED' else ''
    _event(db,row,context.user_id,'TRANSITION',{'from':before,'to':row.status,'blocker':row.blocker})
    db.commit();return row


def attach(db,context,row,asset_id:int):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    asset=workspace_scope.require_asset(db,context,asset_id)
    if asset.profile_id!=row.profile_id:raise workspace_scope.TenantAccessDenied('Asset belongs to another profile')
    if db.get(ArtifactAsset,(row.id,asset_id)):return row
    if row.slot_id or row.status in {'READY_FOR_REVIEW','QA_PENDING','REVIEW','CANCELLED','REJECTED'}:raise ValueError('Derive a new media revision; current artifact is frozen')
    _claim(db,row,row.revision)
    db.add(ArtifactAsset(artifact_id=row.id,asset_id=asset_id))
    _event(db,row,context.user_id,'ATTACH',{'asset_id':asset_id})
    db.commit();return row


class ReviewHandoff(BaseModel):
    model_config=ConfigDict(extra='forbid')
    platform:Literal['facebook','instagram','tiktok']|None=None


def handoff(db,context,row,request:ReviewHandoff):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    if row.slot_id:return row
    if row.status!='READY_FOR_REVIEW' or row.artifact_type!='FINAL_MEDIA':raise ValueError('Final artifact must be ready for Review')
    links=db.scalars(select(ArtifactAsset).where(ArtifactAsset.artifact_id==row.id).order_by(ArtifactAsset.asset_id)).all()
    assets=[db.get(Asset,link.asset_id) for link in links]
    if not assets or any(not a or a.profile_id!=row.profile_id or a.media_type not in {'image','video'} for a in assets):
        raise ValueError('Attach final image/video assets for QA')
    if any(a.media_type=='video' for a in assets) and len(assets)!=1:raise ValueError('One final video per handoff')
    from . import profile_policy
    platform=request.platform or profile_policy.effective_primary_platform(db,row.profile_id) or 'unassigned'
    if platform=='facebook' and len(assets)>1:raise ValueError('Facebook currently supports one final image/video')
    item=db.get(ContentItem,row.content_item_id)
    _claim(db,row,row.revision)
    try:identities.check_binding(db,row.workspace_id,row.profile_id,json.loads(row.production_spec_json))
    except (ValueError,workspace_scope.TenantAccessDenied):db.rollback();raise
    session=ContentSession(profile_id=row.profile_id,campaign_id=item.campaign_id,kind='content_run',
        request_key=f'artifact-{row.id}-review',goal=row.title,status='QUEUED',
        context_json=json.dumps(dict(workspace_id=row.workspace_id,target_profile_ids=[row.profile_id],
            target_count=1,output_type='SOCIAL_POST_CANDIDATE',approval_required=True,source_artifact_id=row.id)))
    db.add(session);db.flush()
    slot=EditorialSlot(session_id=session.id,profile_id=row.profile_id,campaign_id=item.campaign_id,
        slot_key=f'artifact-{row.id}',status='MEDIA_SELECTED',scheduled_for=datetime.utcnow()+timedelta(days=1),
        theme=item.title,media_query=item.title,format='reel' if assets[0].media_type=='video' else 'carousel' if len(assets)>1 else 'photo',
        platform=platform,rationale='Final media supplied for production artifact; QA and human Review required.',
        creative_brief_json=json.dumps({'artifact_id':row.id,'production_payload':json.loads(row.payload_json),
            'production_spec':json.loads(row.production_spec_json),'source':'production_artifact'}))
    db.add(slot);db.flush()
    for asset in assets:db.add(SlotAsset(slot_id=slot.id,profile_id=row.profile_id,asset_id=asset.id,origin='production_artifact',status='SELECTED'))
    media_key=f'artifact-{row.id}-media'
    db.add(PipelineJob(session_id=session.id,profile_id=row.profile_id,job_key=media_key,job_type='MEDIA',status='DONE',priority=40,result_json='{"explicit_media":true}'))
    quality_key=f'quality-slot-{slot.id}'
    for key,kind,dependency,priority in [(quality_key,'QUALITY',media_key,41),(f'copy-slot-{slot.id}','COPY',quality_key,42)]:
        db.add(PipelineJob(session_id=session.id,profile_id=row.profile_id,job_key=key,job_type=kind,priority=priority,max_attempts=3,
                           payload_json=json.dumps({'slot_id':slot.id,'depends_on':dependency})))
    db.add(PipelineJob(session_id=session.id,profile_id=row.profile_id,job_key='review',job_type='REVIEW',priority=70))
    row.slot_id=slot.id;row.status='QA_PENDING';row.blocker=''
    _event(db,row,context.user_id,'REVIEW_HANDOFF',{'session_id':session.id,'slot_id':slot.id})
    db.commit();return row


def sync_review(db,session_id):
    rows=db.scalars(select(ProductionArtifact).join(EditorialSlot,EditorialSlot.id==ProductionArtifact.slot_id)
        .where(EditorialSlot.session_id==session_id,ProductionArtifact.status.in_(['QA_PENDING','IN_PRODUCTION']))).all()
    for row in rows:
        slot=db.get(EditorialSlot,row.slot_id)
        if slot.status=='WAITING_FOR_HUMAN':
            row.status='REVIEW';row.revision+=1;row.blocker=''
            _event(db,row,None,'QA_REVIEW_READY',{'slot_id':slot.id})
        elif slot.status.endswith('_GAP'):
            failures=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session_id,PipelineJob.status=='FAILED')).all()
            jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session_id)).all()
            if failures or all(j.status in {'DONE','FAILED','CANCELLED'} for j in jobs):
                row.status='BLOCKED';row.revision+=1
                row.blocker='; '.join(j.error for j in failures)[:2000] or 'QA rejected final media; inspect quality receipts before a new production attempt'
                _event(db,row,None,'QA_BLOCKED',{'slot_id':slot.id,'error':row.blocker})
    db.commit()


def _production_strategy_context(plan:dict)->dict:
    strategy=plan.get('strategy') or {}
    if not isinstance(strategy,dict):
        return {}

    compact={
        key:strategy[key]
        for key in ('profile_id','horizon_days','frequency','allocation','formats','timing','policy')
        if key in strategy
    }

    themes=strategy.get('themes')
    if isinstance(themes,list):
        fields=(
            'theme','priority_score','trend_status','trend_direction',
            'performance_score','market_score','business_score','paid_score'
        )
        compact['themes']=[
            {key:item.get(key) for key in fields if item.get(key) is not None}
            for item in themes[:8]
            if isinstance(item,dict)
        ]

    return compact


def _artifact_response_format(indices:list[int],require_shots:bool=False)->dict:
    shot_min_items=1 if require_shots else 0
    return {
        'type':'json_schema',
        'json_schema':{
            'name':'artifact_plan',
            'strict':True,
            'schema':{
                'type':'object',
                'additionalProperties':False,
                'required':['items'],
                'properties':{
                    'items':{
                        'type':'array',
                        'minItems':len(indices),
                        'maxItems':len(indices),
                        'items':{
                            'type':'object',
                            'additionalProperties':False,
                            'required':['index','title','payload'],
                            'properties':{
                                'index':{'type':'integer','enum':indices},
                                'title':{'type':'string','minLength':1},
                                'payload':{
                                    'type':'object',
                                    'additionalProperties':False,
                                    'required':['text','shots'],
                                    'properties':{
                                        'text':{'type':'string','minLength':1},
                                        'shots':{
                                            'type':'array',
                                            'minItems':shot_min_items,
                                            'maxItems':20,
                                            'items':{
                                                'type':'object',
                                                'additionalProperties':False,
                                                'required':['shot_number','subject'],
                                                'properties':{
                                                    'shot_number':{'type':'integer','minimum':1},
                                                    'subject':{'type':'string','minLength':1},
                                                },
                                            },
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
    }


def _response_format_unsupported(response)->bool:
    if getattr(response,'status_code',None) not in {400,422}:
        return False
    try:
        body=response.json()
    except Exception:
        return False
    if not isinstance(body,dict):
        return False
    error=body.get('error')
    if isinstance(error,dict):
        param=str(error.get('param') or '').strip().lower()
        message=str(error.get('message') or '').strip().lower()
    else:
        param=''
        message=str(body.get('detail') or error or '').strip().lower()
    unsupported=any(token in message for token in (
        'not supported','unsupported','unknown','unrecognized','not available'
    ))
    return unsupported and (
        param=='response_format'
        or 'response_format' in message
        or 'json_schema' in message
    )


def _post_artifact_chat(url:str,*,json:dict,timeout:float):
    response=httpx.post(url,json=json,timeout=timeout)
    if not _response_format_unsupported(response):
        return response
    retry_payload=dict(json)
    retry_payload.pop('response_format',None)
    return httpx.post(url,json=retry_payload,timeout=timeout)


def generate_run(db,session):
    """One bounded local-model batch, safely retaining committed artifact outputs on retry."""
    request=json.loads(session.context_json)
    profile=db.get(Profile,session.profile_id)
    if not profile or profile.workspace_id!=request["workspace_id"]:
        raise TerminalJobError("Production profile outside request workspace")
    from . import creative_planner
    cfg=creative_planner._cfg()
    existing=db.scalars(select(ContentItem).where(ContentItem.session_id==session.id)).all()
    complete={item.item_key for item in existing if db.scalar(select(ProductionArtifact.id).where(ProductionArtifact.content_item_id==item.id))}
    missing=[n for n in range(1,request['target_count']+1) if f'run-{session.id}-{n}' not in complete]
    if not missing:return {'artifacts':len(complete),'reused':True}
    binding=request.get('_identity_binding') or request.get('production_spec') or ProductionSpec(identity_mode='NONE').model_dump()
    try:identities.check_binding(db,request['workspace_id'],session.profile_id,binding)
    except (ValueError,workspace_scope.TenantAccessDenied) as exc:raise TerminalJobError(str(exc)) from exc
    if not cfg['model']:raise RuntimeError('Configure local planner model for production artifacts')
    from . import lmstudio_manager
    lmstudio_manager.restore_for_ai_stage('plan')
    user=dict(operator_brief=session.goal,profile=dict(id=profile.id,description=profile.description,tone=profile.tone_prompt),
        strategy=_production_strategy_context(json.loads(session.plan_json or '{}')),output_type=request['output_type'],
        horizon_days=request['horizon_days'],start_date=request.get('start_date'),indices=missing,
        schema={'items':[{'index':'requested integer index','title':'specific title','payload':{'text':'complete usable script/brief, not a placeholder','shots':[ShotSpec(shot_number=1,subject='visible subject').model_dump()]}}]})
    from . import multi_profile
    user['target_brand']=multi_profile.brand_context(db,profile.id)
    snapshot=binding.get('identity_snapshot') or {}
    user['identity']={key:snapshot.get(key) for key in ('id','revision','display_name','description','personality_guidance','appearance_guidance','default_language')} if snapshot else None
    response=_post_artifact_chat(cfg['base_url']+'/chat/completions',json=dict(model=cfg['model'],temperature=.2,max_tokens=8000,
        messages=[{'role':'system','content':(
            'Return ONLY valid JSON. The top-level object MUST contain exactly the key "items". '
            '"items" MUST be an array with exactly one object for every integer supplied in user.indices. '
            'Each object MUST contain: "index" equal to the requested integer, a non-empty "title", and '
            '"payload" containing a non-empty complete usable "text" plus a "shots" array. '
            'Required shape: {"items":[{"index":1,"title":"specific title","payload":{"text":"complete usable script or brief","shots":[{"shot_number":1,"subject":"visible subject"}]}}]}. '
            'Do not return top-level title, payload, notes, explanation, commentary or markdown outside the JSON object. '
            'Plan useful varied production artifacts from the brief and profile. Preserve facts; never invent evidence, '
            'rights or identity authorization. No publication, workflow execution or scheduling. Do not return placeholder templates.'
        )},
                  {'role':'user','content':json.dumps(user,ensure_ascii=False)}],response_format=_artifact_response_format(
            missing,
            require_shots=request['output_type'] in {'SHOT_LIST','STORYBOARD'}
        )),timeout=180)
    response.raise_for_status()
    raw=response.json()['choices'][0]['message']['content'].strip()
    if raw.startswith('```'):raw=raw.split('\n',1)[-1].rsplit('```',1)[0].strip()
    data=json.loads(raw)
    items=data.get('items')
    if not isinstance(items,list):raise ValueError('Artifact model returned invalid items')
    errors=[]
    from .tenancy import TenantContext
    context=TenantContext(user_id=request.get('created_by'),workspace_id=request['workspace_id'],role='owner')
    for entry in items:
        try:
            index=entry['index']
            if type(index) is not int or index not in missing:raise ValueError('Unexpected artifact index')
            key=f'run-{session.id}-{index}'
            if db.scalar(select(ContentItem.id).where(ContentItem.profile_id==session.profile_id,ContentItem.item_key==key)):continue
            title=entry['title'];payload=entry['payload']
            if not isinstance(title,str) or not title.strip() or not isinstance(payload,dict) or not isinstance(payload.get('text'),str) or not payload['text'].strip():raise ValueError('Incomplete artifact output')
            if request['output_type'] in {'SHOT_LIST','STORYBOARD'} and not payload.get('shots'):raise ValueError('Structured shots required')
            spec=binding
            _validate(db,request['workspace_id'],session.profile_id,payload,spec)
            item=ContentItem(workspace_id=request['workspace_id'],profile_id=session.profile_id,campaign_id=session.campaign_id,
                session_id=session.id,item_key=key,title=title[:250])
            db.add(item);db.flush()
            identities.check_binding(db,request['workspace_id'],session.profile_id,spec)
            row=ProductionArtifact(workspace_id=item.workspace_id,profile_id=item.profile_id,content_item_id=item.id,
                artifact_key='initial',artifact_type=request['output_type'],title=item.title,payload_json=json.dumps(payload,ensure_ascii=False),
                production_spec_json=json.dumps(spec),identity_profile_id=spec.get('identity_profile_id'),
                identity_revision=spec.get('identity_revision'),status='READY_FOR_APPROVAL',origin='content_run',created_by=context.user_id)
            db.add(row);db.flush();_event(db,row,context.user_id,'GENERATE',{'session_id':session.id,'model':cfg['model'],'payload':payload,'production_spec':spec,'title':item.title})
            db.commit()
        except Exception as exc:
            db.rollback();errors.append(str(exc))
    count=db.scalar(select(func.count(ProductionArtifact.id)).join(ContentItem).where(ContentItem.session_id==session.id,ProductionArtifact.artifact_key=="initial")) or 0
    if count<request['target_count']:raise RuntimeError(f'Artifact gap: {count}/{request["target_count"]}; '+ '; '.join(errors)[:2000])
    return {'artifacts':count}
