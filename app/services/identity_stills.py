"""Production still action over the existing PipelineJob / Comfy / QA lifecycle."""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ..models import (ArtifactAsset, Asset, ContentItem, ContentSession, EditorialSlot,
                      PipelineJob, ProductionArtifact, Profile, SlotAsset)
from . import (comfy_engine, comfyui_api, identities, identity_image_renderer as renderer,
               lmstudio_manager, production_artifacts as production, prompt_agent, workspace_scope)
from .job_errors import TerminalJobError

MODE='identity_still'
MAX_GENERATIONS=3


class GenerateStill(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_key:str=Field(default='still-1',pattern=r'^[a-zA-Z0-9_-]{1,60}$')


def progress(job):
    try:value=json.loads(job.result_json or '{}')
    except (ValueError,TypeError):return {'phase':'INVALID_RECEIPT'}
    if not isinstance(value,dict):return {'phase':'INVALID_RECEIPT'}
    value=value.get('generation',value)
    return value if isinstance(value,dict) else {'phase':'INVALID_RECEIPT'}


def media_job(db,artifact):
    slot=db.get(EditorialSlot,artifact.slot_id) if artifact.slot_id else None
    if not slot:return None
    return db.scalar(select(PipelineJob).where(PipelineJob.session_id==slot.session_id,PipelineJob.job_type=='MEDIA_SELECT_OR_GENERATE'))


def describe(db,row):
    children=db.scalars(select(ProductionArtifact).where(ProductionArtifact.parent_id==row.id,ProductionArtifact.origin==MODE).order_by(ProductionArtifact.id)).all()
    receipts=[]
    for child in children:
        job=media_job(db,child)
        if job:
            state=progress(job)
            receipts.append(dict(artifact_id=child.id,job_id=job.id,status=job.status,phase=state.get('phase'),
                fingerprint=state.get('fingerprint'),error=job.error))
    job=media_job(db,row) if row.origin==MODE else None
    current=dict(job_id=job.id,status=job.status,phase=progress(job).get('phase'),error=job.error) if job else None
    authorized=True
    if row.identity_profile_id and row.artifact_type in {'PHOTO_BRIEF','SHOT_LIST'}:
        try:identities.check_binding(db,row.workspace_id,row.profile_id,json.loads(row.production_spec_json))
        except (ValueError,workspace_scope.TenantAccessDenied):authorized=False
    blocked=any(r['status'] in {'PENDING','RUNNING','WAITING_EXTERNAL'} or r['phase'] in {'SUBMITTING','UNKNOWN','INVALID_RECEIPT'} for r in receipts)
    return dict(generation=current,still_attempts=receipts,can_generate_still=(row.artifact_type in {'PHOTO_BRIEF','SHOT_LIST'}
        and row.status in {'TO_PRODUCE','IN_PRODUCTION'} and bool(row.identity_profile_id) and authorized and not blocked and len(receipts)<MAX_GENERATIONS))


def enqueue(db,context,source,request):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    source=production.get(db,context,source.id)
    key=f'still-{source.id}-{request.request_key}'
    existing=db.scalar(select(ProductionArtifact).where(ProductionArtifact.content_item_id==source.content_item_id,ProductionArtifact.artifact_key==key))
    if existing:
        job=media_job(db,existing)
        if not job:raise ValueError('Existing generation receipt is missing; reconcile')
        renderer.validate_references(db,source.workspace_id,json.loads(job.payload_json)['renderer_plan'])
        state=progress(job)
        if state.get('asset_id'):
            asset=db.get(Asset,state['asset_id'])
            if not asset or asset.content_hash!=state.get('asset_hash'):raise ValueError('Committed generation dependency changed; read history and reconcile')
        return existing
    if source.artifact_type not in {'PHOTO_BRIEF','SHOT_LIST'} or source.status not in {'TO_PRODUCE','IN_PRODUCTION'}:
        raise ValueError('Still generation requires an approved PHOTO_BRIEF / SHOT_LIST in production')
    if not source.identity_profile_id:raise ValueError('Select a canonical Identity before generating a still')
    identities.check_binding(db,source.workspace_id,source.profile_id,json.loads(source.production_spec_json))
    if not describe(db,source)['can_generate_still']:raise ValueError('Existing work is active/ambiguous or the three-generation budget is exhausted; inspect its receipt')
    if '/' in source.profile_id or '\\' in source.profile_id or source.profile_id in {'.','..'}:raise ValueError('Profile storage key is incompatible')
    if not prompt_agent.available():raise ValueError('Configure/start the local Prompt Agent before generation')
    from . import generative_qa
    if not generative_qa.available():raise ValueError('Configure generated-media QA before starting identity still generation')
    plan=renderer.prepare(db,source)
    seed=secrets.randbelow(2**63)
    source_revision=source.revision
    production._claim(db,source,source.revision)
    identities.check_binding(db,source.workspace_id,source.profile_id,plan['production_spec'])
    renderer.validate_references(db,source.workspace_id,plan)
    profile=db.get(Profile,source.profile_id)
    payload=json.loads(source.payload_json)
    dependency=dict(source_artifact_id=source.id,source_revision=source_revision,request_key=request.request_key,
        production_payload=payload,renderer_plan=plan,seed=seed,
        profile_context=dict(id=profile.id,name=profile.name,description=profile.description,tone_prompt=profile.tone_prompt),
        prompt_model=prompt_agent._cfg()['model'],prompt_contract=renderer.VERSION)
    dependency['dependency_fingerprint']=renderer.digest(dependency)
    child=ProductionArtifact(workspace_id=source.workspace_id,profile_id=source.profile_id,content_item_id=source.content_item_id,
        parent_id=source.id,artifact_key=key,artifact_type='FINAL_MEDIA',title=(source.title+' — generated still')[:250],
        payload_json=json.dumps(payload),production_spec_json=json.dumps(plan['production_spec']),
        identity_profile_id=source.identity_profile_id,identity_revision=source.identity_revision,
        status='IN_PRODUCTION',origin=MODE,created_by=context.user_id)
    db.add(child);db.flush()
    item=db.get(ContentItem,source.content_item_id)
    session=ContentSession(profile_id=source.profile_id,campaign_id=item.campaign_id,kind='content_run',request_key=f'identity-still-{child.id}',
        goal=source.title,status='QUEUED',context_json=json.dumps(dict(workspace_id=source.workspace_id,target_profile_ids=[source.profile_id],
        target_count=1,output_type='SOCIAL_POST_CANDIDATE',approval_required=True,source_artifact_id=child.id)))
    db.add(session);db.flush()
    slot=EditorialSlot(session_id=session.id,profile_id=source.profile_id,campaign_id=item.campaign_id,slot_key=f'identity-still-{child.id}',
        status='MEDIA_QUEUED',scheduled_for=datetime.utcnow()+timedelta(days=1),theme=source.title,media_query=source.title,
        format='photo',platform='instagram',creative_brief_json=json.dumps(dict(artifact_id=child.id,production_spec=plan['production_spec'],production_payload=payload,source=MODE)))
    db.add(slot);db.flush();child.slot_id=slot.id
    dependency.update(mode=MODE,slot_id=slot.id,artifact_id=child.id,workspace_id=source.workspace_id)
    media_key=f'identity-still-{child.id}'
    db.add(PipelineJob(session_id=session.id,profile_id=source.profile_id,job_type='MEDIA_SELECT_OR_GENERATE',job_key=media_key,
        priority=40,max_attempts=3,payload_json=json.dumps(dependency),result_json=json.dumps(dict(phase='PREPARED'))))
    for kind,dep,priority in [('QUALITY',media_key,41),('COPY',f'quality-slot-{slot.id}',42)]:
        db.add(PipelineJob(session_id=session.id,profile_id=source.profile_id,job_type=kind,job_key=f'{kind.lower()}-slot-{slot.id}',
            priority=priority,max_attempts=3,payload_json=json.dumps(dict(slot_id=slot.id,depends_on=dep))))
    db.add(PipelineJob(session_id=session.id,profile_id=source.profile_id,job_type='REVIEW',job_key='review',priority=70))
    production._event(db,child,context.user_id,'STILL_REQUESTED',dict(source_artifact_id=source.id,dependency_fingerprint=dependency['dependency_fingerprint']))
    production._event(db,source,context.user_id,'STILL_DERIVED',dict(artifact_id=child.id,request_key=request.request_key))
    db.commit();return child


def _owned(db,job):
    data=json.loads(job.payload_json)
    child=db.get(ProductionArtifact,data['artifact_id'])
    slot=db.get(EditorialSlot,data['slot_id'])
    profile=db.get(Profile,job.profile_id)
    if not child or not slot or not profile:raise TerminalJobError('Missing identity still ownership records')
    source=db.get(ProductionArtifact,data['source_artifact_id'])
    if not source or source.id!=child.parent_id or source.profile_id!=job.profile_id or source.content_item_id!=child.content_item_id:
        raise TerminalJobError('Invalid source artifact lineage')
    if not child or not slot or not profile or child.origin!=MODE or child.slot_id!=slot.id or child.profile_id!=job.profile_id or slot.profile_id!=job.profile_id or slot.session_id!=job.session_id or child.workspace_id!=profile.workspace_id or data['workspace_id']!=profile.workspace_id:
        raise TerminalJobError('Invalid identity still ownership / dependency contract')
    if data['renderer_plan'].get('version')!=renderer.VERSION:raise TerminalJobError('Unsupported frozen still renderer contract; reconcile before execution')
    if json.loads(child.production_spec_json)!=data['renderer_plan']['production_spec']:
        raise TerminalJobError('Frozen identity payload no longer matches the canonical artifact')
    return data,child,slot


def execute(db,job):
    data,child,slot=_owned(db,job)
    state=progress(job)
    if state.get('prompt_id') or state.get('asset_id'):
        job.status='WAITING_EXTERNAL';db.commit();return dict(mode=MODE,**state)
    if state.get('phase') not in {'PREPARED','PROMPT_READY'}:raise TerminalJobError('Ambiguous Comfy submission; reconcile before any generation')
    source=db.get(ProductionArtifact,data['source_artifact_id'])
    if source.status not in {'TO_PRODUCE','IN_PRODUCTION'}:raise TerminalJobError('Source production is no longer approved/active')
    plan=data['renderer_plan']
    try:
        identities.check_binding(db,child.workspace_id,child.profile_id,plan['production_spec'])
        renderer.validate_references(db,child.workspace_id,plan)
    except (ValueError,workspace_scope.TenantAccessDenied) as exc:raise TerminalJobError(str(exc)) from exc
    if not state.get('prompts'):
        if prompt_agent._cfg()['model']!=data['prompt_model']:raise TerminalJobError('Prompt model changed before execution; derive a new request')
        lmstudio_manager.restore_for_ai_stage('plan')
        brief=json.dumps(data['production_payload'],ensure_ascii=False)
        batch=prompt_agent.build_prompt_batch(dict(id=slot.id,user_brief=brief,theme=slot.theme,format='photo',
            creative_brief=dict(semantic_content=data['production_payload'])),dict(**data['profile_context'],manual_mode=True,fixed_identity=True),candidates=1)
        item=batch['items'][0]
        negative=' '.join(x for x in (batch.get('global_negative',''),item.get('negative','')) if x)
        state.update(phase='PROMPT_READY',prompts=renderer.compose(plan,item['positive'],negative,data['production_payload'].get('style_guidance','')),prompt_agent_batch=batch)
        state['fingerprint']=renderer.digest(dict(dependency=data['dependency_fingerprint'],prompts=state['prompts']))
        job.result_json=json.dumps(state);db.commit()
    lmstudio_manager.unload_managed()
    if plan['used_references']:
        try:identities.check_binding(db,child.workspace_id,child.profile_id,plan['production_spec'])
        except (ValueError,workspace_scope.TenantAccessDenied) as exc:raise TerminalJobError(str(exc)) from exc
        ref=plan['used_references'][0]
        asset=db.get(Asset,ref['asset_id'])
        from . import ai_quality
        content=ai_quality.resolve_image(asset).read_bytes()
        import hashlib
        if hashlib.sha256(content).hexdigest()!=ref['input_sha256']:raise TerminalJobError('Frozen reference bytes changed')
        uploaded=comfyui_api.upload_identity_reference(content,child.workspace_id,ref['input_sha256'])
        plan['inputs'][plan['mapping']['reference_image']]=uploaded
        state['uploaded_reference']=uploaded
    # Recheck after model/upload work, under the write claim that authorizes submission.
    production._claim(db,child,child.revision)
    try:
        db.refresh(source)
        if source.status not in {'TO_PRODUCE','IN_PRODUCTION'} or child.status!='IN_PRODUCTION':
            raise ValueError('Production was cancelled or changed before submission')
        identities.check_binding(db,child.workspace_id,child.profile_id,plan['production_spec'])
        renderer.validate_references(db,child.workspace_id,plan)
    except (ValueError,workspace_scope.TenantAccessDenied) as exc:
        db.rollback();raise TerminalJobError(str(exc)) from exc
    # Persist the uncertainty window BEFORE the external write, never after it.
    state['phase']='SUBMITTING';job.result_json=json.dumps(state)
    production._event(db,child,None,'STILL_SUBMITTING',dict(fingerprint=state['fingerprint']))
    db.commit()
    try:
        result=renderer.submit(plan,state['prompts'],data['seed'],f'content_os/identity/{job.id}',f'content-os-identity-{job.id}')
        prompt_id=result['prompt_id']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',prompt_id):raise ValueError('Invalid Comfy prompt receipt')
    except Exception as exc:
        state['phase']='UNKNOWN';job.result_json=json.dumps(state);db.commit()
        raise TerminalJobError('Comfy submission ambiguous/failed; inspect Comfy receipts before retry: '+str(exc)) from exc
    state.update(phase='SUBMITTED',prompt_id=prompt_id,generation_debug=result.get('generation_debug'),effective_inputs=plan['inputs'])
    if result.get('generation_debug'):
        state['effective_prompts']=dict(final_positive_prompt=result['generation_debug']['final_positive_prompt'],final_negative_prompt=result['generation_debug']['final_negative_prompt'],workflow_prompt_nodes=result['generation_debug'].get('workflow_prompt_nodes',[]))
    slot.status='GENERATING';job.result_json=json.dumps(state);job.status='WAITING_EXTERNAL';db.commit()
    return dict(mode=MODE,**state)


def collect(db,job):
    data,child,slot=_owned(db,job)
    state=progress(job)
    if state.get('asset_id'):
        asset=db.get(Asset,state['asset_id'])
        if not asset or asset.profile_id!=job.profile_id or asset.content_hash!=state.get('asset_hash'):
            raise TerminalJobError('Committed generated Asset changed or disappeared; preserve receipt and reconcile')
        return dict(ready_for_quality=True,registered_assets=[dict(id=asset.id)],asset_id=asset.id)
    if not state.get('prompt_id'):raise TerminalJobError('No durable Comfy submission receipt')
    plan=data['renderer_plan']
    identity=identities.asset_provenance(plan['production_spec'],'image')
    identity.update(reference_pack=identity['reference_assets'],reference_assets=plan['used_references'],
                    identity_validation='NOT_VALIDATED',reference_conditioning=plan['reference_conditioning'])
    metadata=dict(identity=identity,fingerprint=state['fingerprint'],dependency_fingerprint=data['dependency_fingerprint'],
        workflow=dict(id=plan['template_id'],version=plan['workflow_hash']),adapter=plan['adapter'],seed=data['seed'],
        prompt_composition=state['prompts'],effective_prompts=state.get('effective_prompts',state['prompts']),effective_inputs=state.get('effective_inputs',plan['inputs']),
        source_artifact_id=data['source_artifact_id'],artifact_id=child.id,session_id=job.session_id,job_id=job.id,
        prompt_model=data['prompt_model'])
    result=comfy_engine.collect_to_library(db,profile_id=job.profile_id,prompt_id=state['prompt_id'],template_id=plan['template_id'],
        generation_metadata=metadata,single_image=True)
    if not result['registered_assets']:
        if result['status'] in {'error','failed','completed_no_outputs'}:
            state['phase']='REJECTED';job.result_json=json.dumps(state);db.commit()
            raise TerminalJobError('Comfy definitively failed without a still output')
        return dict(ready_for_quality=False,pending_prompt_ids=[state['prompt_id']],errors=[])
    asset=db.get(Asset,result['registered_assets'][0]['id'])
    if not db.get(ArtifactAsset,(child.id,asset.id)):db.add(ArtifactAsset(artifact_id=child.id,asset_id=asset.id))
    if not db.scalar(select(SlotAsset).where(SlotAsset.slot_id==slot.id,SlotAsset.asset_id==asset.id)):
        db.add(SlotAsset(slot_id=slot.id,profile_id=job.profile_id,asset_id=asset.id,origin='comfyui',status='CANDIDATE'))
    state.update(phase='ASSET_COMMITTED',asset_id=asset.id,asset_hash=asset.content_hash)
    job.result_json=json.dumps(state)
    if child.status in {'CANCELLED','REJECTED'}:slot.status='MEDIA_GAP'
    else:child.status='QA_PENDING';slot.status='GENERATED'
    production._event(db,child,None,'STILL_COLLECTED',dict(asset_id=asset.id,fingerprint=state['fingerprint']))
    db.commit()
    return dict(ready_for_quality=True,registered_assets=[dict(id=asset.id)],asset_id=asset.id)
