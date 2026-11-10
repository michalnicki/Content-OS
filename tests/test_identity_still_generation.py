import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import (ArtifactAsset, Asset, EditorialSlot, PipelineJob, Post, ProductionArtifact, Profile, ReviewOption, SlotAsset)
from app.services import (ai_quality, autonomy, comfy_engine, comfyui_api, content_runs, generative_qa, identities,
                          identity_image_renderer as renderer, identity_stills as stills, job_queue,
                          production_artifacts as production, prompt_agent, quality_orchestrator, review_service)
from app.services.tenancy import TenantAccessDenied, TenantContext
from test_content_runs import setup, drain
from test_identity_character_library import character, edit
from test_production_artifacts import move, model

ORIGINAL_ASSESS=generative_qa.assess_generated


def workflow(reference=False):
    value={
        '1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':'approved-base.safetensors'}},
        '2':{'class_type':'LoraLoader','inputs':{'model':['1',0],'clip':['1',1],'lora_name':'{{IDENTITY_LORA}}','strength_model':'{{IDENTITY_STRENGTH}}','strength_clip':'{{IDENTITY_STRENGTH}}'}},
        '3':{'class_type':'CLIPTextEncode','inputs':{'text':'{{POSITIVE_PROMPT}}','clip':['2',1]}},
        '4':{'class_type':'CLIPTextEncode','inputs':{'text':'{{NEGATIVE_PROMPT}}','clip':['2',1]}},
        '5':{'class_type':'EmptyLatentImage','inputs':{'width':'{{WIDTH}}','height':'{{HEIGHT}}','batch_size':1}},
        '6':{'class_type':'KSampler','inputs':{'model':['2',0],'positive':['3',0],'negative':['4',0],'latent_image':['5',0],'seed':'{{SEED}}'}},
        '7':{'class_type':'VAEDecode','inputs':{'samples':['6',0],'vae':['1',2]}},
        '8':{'class_type':'SaveImage','inputs':{'images':['7',0],'filename_prefix':'{{FILENAME_PREFIX}}'}},
    }
    if reference:
        value['9']={'class_type':'LoadImage','inputs':{'image':'{{IDENTITY_REFERENCE}}'}}
        value['10']={'class_type':'VAEEncode','inputs':{'pixels':['9',0],'vae':['1',2]}}
        value['6']['inputs']['latent_image']=['10',0]
    return value


@pytest.fixture
def environment(setup,tmp_path,monkeypatch):
    db,factory,ctx=setup
    folder=tmp_path/'workflows';folder.mkdir()
    template=folder/'approved.json';template.write_text(json.dumps(workflow()))
    meta=folder/'approved.meta.json';meta.write_text(json.dumps({'identity_inputs':{'version':1,'base_model':'base-v1','lora_name':'IDENTITY_LORA','lora_strength':'IDENTITY_STRENGTH'}}))
    registry=tmp_path/'adapters.json';registry.write_text(json.dumps({'kasia-adapter':{'workspace_id':'w','version':'v1','base_model':'base-v1','lora_name':'approved/kasia-v1.safetensors'}}))
    monkeypatch.setenv('COMFYUI_WORKFLOW_DIR',str(folder));monkeypatch.setenv('CONTENT_OS_IDENTITY_STILL_TEMPLATE_ID','approved')
    monkeypatch.setenv('CONTENT_OS_IDENTITY_IMAGE_ADAPTERS_FILE',str(registry));monkeypatch.setenv('CONTENT_OS_GENERATED_DIR',str(tmp_path/'generated'))
    monkeypatch.setenv('CONTENT_OS_GENERATIVE_QA_MODEL','qa-model')
    monkeypatch.setattr(comfyui_api,'object_info',Mock(return_value={'LoraLoader':{'input':{'required':{'lora_name':[['approved/kasia-v1.safetensors']]}}}}))
    queue=Mock(side_effect=lambda *a,**k:{'prompt_id':f'prompt-{queue.call_count}','number':1})
    monkeypatch.setattr(comfyui_api,'queue_prompt',queue)
    monkeypatch.setattr(comfyui_api,'history',lambda pid:{pid:{'status':{'completed':True},'outputs':{'8':{'images':[{'filename':'output.png','subfolder':'','type':'output'}]}}}})
    output=io.BytesIO();Image.new('RGB',(24,24),(21,24,31)).save(output,'PNG')
    monkeypatch.setattr(comfyui_api,'fetch_output',lambda info:output.getvalue())
    monkeypatch.setattr(comfyui_api,'free_memory',lambda **k:{'ok':True})
    planner=Mock(return_value={'global_negative':'text','items':[{'positive':'food preparation on a table','negative':'blur','seed_hint':999,'key':'one'}]})
    monkeypatch.setattr(prompt_agent,'build_prompt_batch',planner)
    monkeypatch.setattr(ai_quality,'assess',lambda *a,**k:{'overall_score':95,'vision':{'subject':'food preparation','tags':['food'],'issues':[]}})
    monkeypatch.setattr(generative_qa,'assess_generated',lambda *a,**k:{'score':95,'hard_reject':False,'identity_validation':'NOT_VALIDATED'})
    identity=character(db,ctx,generation_config={'image':{'adapter_id':'kasia-adapter','version':'v1','base_model':'base-v1','trigger_token':'kasia-token','strength':0.7}},appearance_guidance='green outfit')
    def source(key='brief',**kwargs):
        row=production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key=key,artifact_type='PHOTO_BRIEF',title='food',payload={'text':'Photograph food preparation at a table.'},production_spec=production.ProductionSpec(identity_profile_id=identity.id),**kwargs))
        for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):move(db,ctx,row,status)
        return row
    return SimpleNamespace(db=db,factory=factory,ctx=ctx,identity=identity,source=source,queue=queue,planner=planner,template=template,meta=meta,registry=registry,monkeypatch=monkeypatch)


def generated(e):
    source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    drain(e.db)
    job=stills.media_job(e.db,child)
    assert job.status=='WAITING_EXTERNAL'
    autonomy.collect_external(e.db,operator_only=True)
    drain(e.db)
    return source,child,job


def test_authorized_still_generates_asset_lineage_qa_review_without_post(environment):
    e=environment
    source,child,job=generated(e)
    assert source.status=='TO_PRODUCE' and child.status=='REVIEW'
    assert child.parent_id==source.id and child.content_item_id==source.content_item_id
    e.queue.assert_called_once();e.planner.assert_called_once()
    graph=e.queue.call_args.args[0]
    assert graph['2']['inputs']['lora_name']=='approved/kasia-v1.safetensors'
    assert graph['2']['inputs']['strength_model']==0.7
    assert 'kasia-token green outfit' in graph['3']['inputs']['text']
    assert set(graph)==set(workflow())
    assert graph['6']['inputs']['model']==['2',0]
    assert graph['4']['inputs']['text']=='text blur'
    asset=e.db.scalar(select(Asset).join(ArtifactAsset).where(ArtifactAsset.artifact_id==child.id))
    metadata=json.loads(asset.tags)['generation']
    assert metadata['identity']['identity_profile_id']==e.identity.id
    assert metadata['identity']['identity_revision']==child.identity_revision
    assert metadata['identity']['reference_conditioning']=='UNSUPPORTED'
    assert metadata['identity']['identity_validation']=='NOT_VALIDATED'
    assert metadata['workflow']['version'] and metadata['seed']==graph['6']['inputs']['seed']
    assert metadata['source_artifact_id']==source.id and metadata['artifact_id']==child.id
    slot=e.db.get(EditorialSlot,child.slot_id)
    assert quality_orchestrator.review_media_verified(e.db,slot)
    assert review_service.feed(e.db,'p')['remaining']==1
    assert e.db.scalar(select(Post)) is None
    from app.services import meta_api
    meta_api._request.assert_not_called()
    from app.models import ProfilePolicy
    e.db.get(ProfilePolicy,'p').publishing_enabled=False;e.db.commit()
    option=e.db.scalar(select(ReviewOption).where(ReviewOption.slot_id==child.slot_id))
    accepted=review_service.approve_option(e.db,option.id)
    assert review_service.approve_option(e.db,option.id)['post_id']==accepted['post_id']
    assert len(e.db.scalars(select(Post)).all())==1
    meta_api._request.assert_not_called()


def test_replay_and_restart_after_submission_reuse_receipt(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill());drain(e.db)
    job=stills.media_job(e.db,child);job.status='RUNNING';e.db.commit()
    sid,cid,jid=source.id,child.id,job.id;e.db.close();db=e.factory()
    content_runs.recover(db)
    assert db.get(PipelineJob,jid).status=='WAITING_EXTERNAL'
    assert stills.enqueue(db,e.ctx,db.get(ProductionArtifact,sid),stills.GenerateStill()).id==cid
    autonomy.collect_external(db,operator_only=True);drain(db)
    assert db.get(ProductionArtifact,cid).status=='REVIEW'
    assert stills.enqueue(db,e.ctx,db.get(ProductionArtifact,sid),stills.GenerateStill()).id==cid
    assert len(db.scalars(select(ArtifactAsset)).all())==1
    e.queue.assert_called_once();e.planner.assert_called_once();db.close()


def test_restart_after_asset_commit_before_link_reuses_exact_asset(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill());drain(e.db)
    job=stills.media_job(e.db,child)
    original=comfy_engine.collect_to_library
    def interrupted(*args,**kwargs):
        result=original(*args,**kwargs)
        raise RuntimeError('exit after Asset commit')
    with e.monkeypatch.context() as patch:
        patch.setattr(comfy_engine,'collect_to_library',interrupted)
        with pytest.raises(RuntimeError):stills.collect(e.db,job)
    asset_ids=e.db.scalars(select(Asset.id).where(Asset.source=='comfyui')).all()
    assert len(asset_ids)==1 and e.db.scalar(select(ArtifactAsset)) is None
    jid,cid=job.id,child.id;e.db.close();db=e.factory()
    content_runs.recover(db)
    stills.collect(db,db.get(PipelineJob,jid));autonomy.collect_external(db,operator_only=True);drain(db)
    assert db.scalars(select(Asset.id).where(Asset.source=='comfyui')).all()==asset_ids
    assert len(db.scalars(select(ArtifactAsset)).all())==1
    assert db.get(ProductionArtifact,cid).status=='REVIEW'
    e.queue.assert_called_once();db.close()


def test_ambiguous_submission_never_retries_or_allows_a_fresh_key(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    e.queue.side_effect=TimeoutError('response lost')
    drain(e.db)
    job=stills.media_job(e.db,child)
    assert job.status=='FAILED' and stills.progress(job)['phase']=='UNKNOWN'
    content_runs.recover(e.db);drain(e.db)
    with pytest.raises(ValueError):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill(request_key='another'))
    assert stills.enqueue(e.db,e.ctx,source,stills.GenerateStill()).id==child.id
    e.queue.assert_called_once()


def test_frozen_identity_workflow_and_resources_survive_later_edits(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    version=child.identity_revision
    edit(e.db,e.ctx,e.identity,appearance_guidance='red outfit',generation_config={'image':{'adapter_id':'other-adapter','version':'v2','base_model':'other-base'}})
    e.template.write_text('{}');e.registry.write_text('{}')
    drain(e.db)
    graph=e.queue.call_args.args[0]
    assert graph['2']['inputs']['lora_name']=='approved/kasia-v1.safetensors'
    assert 'green outfit' in graph['3']['inputs']['text'] and 'red outfit' not in graph['3']['inputs']['text']
    assert child.identity_revision==version


@pytest.mark.parametrize('change',[{'active':False},{'visual_authorization':'REVOKED'},{'classification':'REAL','visual_authorization':'PENDING','voice_authorization':'PENDING'}])
def test_current_authorization_blocks_new_execution(environment,change):
    e=environment;source=e.source()
    edit(e.db,e.ctx,e.identity,**change)
    with pytest.raises(ValueError):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    e.queue.assert_not_called()


def test_authorization_revoked_after_enqueue_blocks_comfy(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    edit(e.db,e.ctx,e.identity,visual_authorization='REVOKED');drain(e.db)
    assert stills.media_job(e.db,child).status=='FAILED'
    assert child.status=='BLOCKED';e.queue.assert_not_called()


@pytest.mark.parametrize('config',[{'adapter_id':'../../secret'},{'model_reference':'/etc/passwd'},{'base_model':'wrong'},{'workflow_key':'other'},{'version':'missing'},{'strength':0}])
def test_untrusted_paths_and_incompatible_configuration_are_blocked(environment,config):
    e=environment
    image=dict(adapter_id='kasia-adapter',version='v1',base_model='base-v1',strength=.7);image.update(config)
    edit(e.db,e.ctx,e.identity,generation_config={'image':image})
    source=e.source()
    with pytest.raises(ValueError):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    assert e.db.scalar(select(PipelineJob)) is None


def test_reference_selection_is_frozen_deterministic_and_not_all_assets(environment):
    e=environment
    for aid,role,priority in [(1,'FACE',0),(2,'MASTER_IDENTITY',9),(3,'STYLE',0)]:
        identities.attach(e.db,e.ctx,e.identity,aid,identities.ReferenceRequest(revision=e.identity.revision,role=role,priority=priority))
    e.template.write_text(json.dumps(workflow(True)))
    data=json.loads(e.meta.read_text());data['identity_inputs']['reference_image']='IDENTITY_REFERENCE';e.meta.write_text(json.dumps(data))
    upload=Mock(return_value='content_os_identity/reference.png');e.monkeypatch.setattr(comfyui_api,'upload_identity_reference',upload)
    source,child,job=generated(e)
    assert upload.call_count==1
    metadata=json.loads(e.db.scalar(select(Asset).where(Asset.source=='comfyui')).tags)['generation']['identity']
    assert [r['asset_id'] for r in metadata['reference_assets']]==[2]
    assert metadata['reference_assets'][0]['input_sha256']
    assert len(metadata['reference_pack'])==3
    assert e.queue.call_args.args[0]['9']['inputs']['image']=='content_os_identity/reference.png'


def test_reference_hash_changes_block_dependent_generation_and_qa(environment):
    e=environment
    identities.attach(e.db,e.ctx,e.identity,1,identities.ReferenceRequest(revision=e.identity.revision,role='FACE'))
    source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    e.db.get(Asset,1).content_hash='changed';e.db.commit();drain(e.db)
    assert stills.media_job(e.db,child).status=='FAILED';e.queue.assert_not_called()
    with pytest.raises(ValueError,match='reference pack'):renderer.prepare(e.db,source)


def test_qa_rejection_preserves_source_and_output_without_review(environment):
    e=environment
    e.monkeypatch.setattr(generative_qa,'assess_generated',lambda *a,**k:{'score':1,'hard_reject':True,'identity_validation':'NOT_VALIDATED'})
    source,child,job=generated(e)
    assert child.status=='BLOCKED'
    assert source.status=='TO_PRODUCE' and json.loads(source.payload_json)['text']
    assert e.db.scalar(select(ReviewOption)) is None and e.db.scalar(select(Post)) is None
    assert len(e.db.scalars(select(ArtifactAsset)).all())==1


def test_prompt_failures_retry_bounded_before_any_comfy_write(environment):
    e=environment;source=e.source()
    e.planner.side_effect=ValueError('bad local-model JSON')
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill());drain(e.db)
    assert e.planner.call_count==3 and stills.media_job(e.db,child).status=='FAILED'
    e.queue.assert_not_called()


def test_profile_availability_and_workspace_isolation(environment):
    e=environment;source=e.source()
    identities.allow_profile(e.db,e.ctx,e.identity,'p',identities.RevisionRequest(revision=e.identity.revision),False)
    with pytest.raises(ValueError):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    other=TenantContext(user_id='v',workspace_id='other',role='owner')
    with pytest.raises(TenantAccessDenied):production.get(e.db,other,source.id)
    with pytest.raises(TenantAccessDenied):stills.enqueue(e.db,other,source,stills.GenerateStill())


def test_fingerprint_changes_for_identity_version_but_unchanged_plan_is_stable(environment):
    e=environment;source=e.source()
    before=renderer.prepare(e.db,source)
    assert renderer.digest(before)==renderer.digest(renderer.prepare(e.db,source))
    edit(e.db,e.ctx,e.identity,appearance_guidance='new appearance')
    # Previously bound work remains pinned, a newly bound brief uses the new revision.
    assert renderer.digest(renderer.prepare(e.db,source))==renderer.digest(before)
    newer=e.source('new-brief')
    assert renderer.digest(renderer.prepare(e.db,newer))!=renderer.digest(before)


def test_restart_before_submit_reuses_prompt_and_after_submit_intent_blocks(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    job=stills.media_job(e.db,child)
    prompts=renderer.compose(json.loads(job.payload_json)['renderer_plan'],'saved semantic prompt','negative')
    job.result_json=json.dumps(dict(phase='PROMPT_READY',prompts=prompts,fingerprint='saved-fingerprint'))
    job.status='RUNNING';e.db.commit()
    content_runs.recover(e.db);drain(e.db)
    e.planner.assert_not_called();e.queue.assert_called_once()
    # A second request cannot bypass a persisted unresolved submission window.
    e.db.get(EditorialSlot,child.slot_id).status='MEDIA_QUEUED'
    job.result_json=json.dumps(dict(phase='SUBMITTING'));job.status='RUNNING';e.db.commit()
    content_runs.recover(e.db)
    assert job.status=='FAILED'
    with pytest.raises(ValueError):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill(request_key='new'))
    e.queue.assert_called_once()


def test_missing_resource_hook_or_reference_is_explicitly_blocked(environment):
    e=environment;source=e.source()
    e.monkeypatch.setattr(comfyui_api,'object_info',lambda *a:{})
    with pytest.raises(ValueError,match='Adapter missing'):renderer.prepare(e.db,source)
    e.monkeypatch.setattr(comfyui_api,'object_info',lambda *a:{'LoraLoader':{'input':{'required':{'lora_name':[['approved/kasia-v1.safetensors']]}}}})
    meta=json.loads(e.meta.read_text());meta['identity_inputs']['reference_image']='IDENTITY_REFERENCE';e.meta.write_text(json.dumps(meta))
    e.template.write_text(json.dumps(workflow(True)))
    with pytest.raises(ValueError,match='Reference pack missing'):renderer.prepare(e.db,source)
    graph=workflow();graph['6']['inputs']['model']=['1',0];graph['3']['inputs']['clip']=['1',1];graph['4']['inputs']['clip']=['1',1]
    e.template.write_text(json.dumps(graph))
    with pytest.raises(ValueError,match='disconnected'):renderer.prepare(e.db,source)
    graph=workflow();graph['9']={'class_type':'LoadImage','inputs':{'image':'another-person.png'}}
    e.template.write_text(json.dumps(graph))
    with pytest.raises(ValueError,match='static reference'):renderer.prepare(e.db,source)
    graph=workflow();graph['9']={'class_type':'LoraLoader','inputs':{'lora_name':'another-person.safetensors'}}
    e.template.write_text(json.dumps(graph))
    with pytest.raises(ValueError,match='static LoRA'):renderer.prepare(e.db,source)


def test_local_gpu_wait_serializes_two_identity_production_sessions(environment):
    e=environment
    first=stills.enqueue(e.db,e.ctx,e.source('first'),stills.GenerateStill())
    second=stills.enqueue(e.db,e.ctx,e.source('second'),stills.GenerateStill())
    drain(e.db)
    assert stills.media_job(e.db,first).status=='WAITING_EXTERNAL'
    assert stills.media_job(e.db,second).status=='PENDING'
    e.queue.assert_called_once()
    autonomy.collect_external(e.db,operator_only=True);drain(e.db)
    assert e.queue.call_count==2


def test_identity_gpu_wait_does_not_block_unrelated_queue_work(environment):
    e=environment
    first=stills.enqueue(e.db,e.ctx,e.source('gpu-wait'),stills.GenerateStill())
    drain(e.db)
    assert stills.media_job(e.db,first).status=='WAITING_EXTERNAL'
    independent=job_queue.create_session(e.db,'p',goal='Independent strategy',kind='content_run',
        context={'output_type':'PHOTO_BRIEF','target_count':1})
    queued=job_queue.enqueue(e.db,independent,'independent-strategy','STRATEGY',priority=10)
    claimed=job_queue.claim_next(e.db,operator_only=True)
    assert claimed is not None and claimed.id==queued.id


def test_definitive_failure_allows_bounded_explicit_regeneration(environment):
    e=environment;source=e.source()
    e.monkeypatch.setattr(comfyui_api,'history',lambda pid:{pid:{'status':{'completed':True},'outputs':{}}})
    for n in range(1,4):
        child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill(request_key=f'attempt-{n}'))
        drain(e.db)
        for _ in range(3):
            job=stills.media_job(e.db,child);job.not_before=None;e.db.commit()
            autonomy.collect_external(e.db,operator_only=True)
        drain(e.db)
        assert stills.media_job(e.db,child).status=='FAILED'
    with pytest.raises(ValueError,match='budget'):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill(request_key='fourth'))
    assert e.queue.call_count==3 and e.db.scalar(select(Post)) is None


def test_content_run_photo_brief_generation_retains_default_frozen_identity(environment):
    e=environment;model(e.monkeypatch)
    identities.set_default(e.db,e.ctx,'p',e.identity.id)
    request=content_runs.RunRequest(target_profile_ids=['p'],brief='Prepare photo briefs',target_count=5,output_type='PHOTO_BRIEF',request_key='photos')
    run=content_runs.create(e.db,e.ctx,request);drain(e.db)
    assert content_runs.describe(e.db,run)['artifact_count']==5
    source=e.db.scalar(select(ProductionArtifact).where(ProductionArtifact.origin=='content_run'))
    for status in ('APPROVED','TO_PRODUCE'):move(e.db,e.ctx,source,status)
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill());drain(e.db)
    assert child.identity_profile_id==source.identity_profile_id and child.identity_revision==source.identity_revision
    assert child.content_item_id==source.content_item_id
    assert content_runs.create(e.db,e.ctx,request).id==run.id
    assert e.db.scalar(select(Post)) is None


def test_canonical_visual_qa_never_uses_an_unrelated_global_identity_reference(environment):
    e=environment;source,child,job=generated(e)
    asset=e.db.scalar(select(Asset).where(Asset.source=='comfyui'))
    e.monkeypatch.setenv('CONTENT_OS_IDENTITY_REFERENCE_IMAGE',e.db.get(Asset,1).path)
    response=Mock();response.json.return_value={'choices':[{'message':{'content':json.dumps(dict(anatomy_score=90,artifact_cleanliness_score=90,realism_score=90,identity_score=99,reject_reasons=[],notes='visual'))}}]}
    post=Mock(return_value=response);e.monkeypatch.setattr(generative_qa.httpx,'post',post)
    result=ORIGINAL_ASSESS(asset,'food')
    assert result['identity_score'] is None and result['identity_validation']=='NOT_VALIDATED'
    assert result['identity_reference_used'] is False
    assert len(post.call_args.kwargs['json']['messages'][0]['content'])==2


def test_identity_still_api_generation_readiness_replay_and_tenant_guards(environment):
    from fastapi.testclient import TestClient
    from app import main
    from app.models import User, Workspace, WorkspaceMember
    e=environment;source=e.source()
    e.db.add_all([User(id='u',email='u@example.invalid',display_name='U'),Workspace(id='w',name='W',slug='w')]);e.db.flush()
    e.db.add(WorkspaceMember(user_id='u',workspace_id='w',role='owner'));e.db.commit()
    e.monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false');e.monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    e.monkeypatch.setattr(main,'SessionLocal',e.factory);e.monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    def dependency():
        with e.factory() as db:yield db
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            response=client.get(f'/api/identities/{e.identity.id}/image-readiness?profile_id=p')
            assert response.status_code==200,response.text
            assert response.json()['status']=='EXECUTION_AVAILABLE' and response.json()['validation']=='NOT_VALIDATED'
            assert client.get(f'/api/identities/{e.identity.id}/image-readiness?profile_id=other').status_code==404
            assert client.post(f'/api/production/artifacts/{source.id}/generate-still',json={'workflow_json':{}}).status_code==422
            first=client.post(f'/api/production/artifacts/{source.id}/generate-still',json={})
            assert first.status_code==200,first.text
            assert first.json()['generation']['status']=='PENDING'
            assert client.post(f'/api/production/artifacts/{source.id}/generate-still',json={}).json()['id']==first.json()['id']
            e.db.refresh(source);drain(e.db);autonomy.collect_external(e.db,operator_only=True);drain(e.db)
            completed=client.get(f'/api/production/artifacts/{first.json()["id"]}').json()
            assert completed['status']=='REVIEW' and len(completed['assets'])==1
            assert completed['identity_revision']==e.identity.revision
            assert client.get(f'/api/production/artifacts/{first.json()["id"]}',headers={'X-Workspace-ID':'other'}).status_code==404
            assert client.post(f'/api/production/artifacts/{source.id}/generate-still',json={},headers={'X-Workspace-ID':'other'}).status_code==404
    finally:main.app.dependency_overrides.clear()


def test_changed_committed_dependency_does_not_recreate_or_reuse_generation(environment):
    e=environment
    identities.attach(e.db,e.ctx,e.identity,1,identities.ReferenceRequest(revision=e.identity.revision,role='FACE'))
    source,child,job=generated(e)
    e.db.get(Asset,1).content_hash='replacement-reference';e.db.commit()
    with pytest.raises(ValueError,match='reference pack'):stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    assert production.get(e.db,e.ctx,child.id).identity_revision==child.identity_revision
    e.queue.assert_called_once()
    assert len(e.db.scalars(select(ArtifactAsset)).all())==1


def test_committed_asset_receipt_without_prompt_id_is_collected_not_resubmitted(environment):
    e=environment;source,child,job=generated(e)
    receipt=stills.progress(job);receipt.pop('prompt_id')
    job.result_json=json.dumps(receipt);job.status='RUNNING';e.db.commit()
    content_runs.recover(e.db)
    assert job.status=='WAITING_EXTERNAL'
    autonomy.collect_external(e.db,operator_only=True);drain(e.db)
    e.queue.assert_called_once()
    assert len(e.db.scalars(select(ArtifactAsset)).all())==1


def test_corrupt_generation_receipt_blocks_automatic_restart(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    job=stills.media_job(e.db,child);job.status='RUNNING';job.result_json='not JSON';e.db.commit()
    content_runs.recover(e.db);drain(e.db)
    assert job.status=='FAILED'
    assert stills.describe(e.db,source)['can_generate_still'] is False
    e.queue.assert_not_called()


def test_effective_workflow_prompt_and_conditioning_provenance_are_both_recorded(environment):
    e=environment
    graph=workflow();graph['3']['inputs']['text']='Approved photo style: {{POSITIVE_PROMPT}}'
    e.template.write_text(json.dumps(graph))
    source,child,job=generated(e)
    metadata=json.loads(e.db.scalar(select(Asset).where(Asset.source=='comfyui')).tags)['generation']
    assert metadata['effective_prompts']['final_positive_prompt'].startswith('Approved photo style:')
    assert metadata['prompt_composition']['semantic_content']=='food preparation on a table'
    assert metadata['prompt_composition']['identity_conditioning']=='kasia-token green outfit'
    assert 'notes' not in metadata['effective_prompts']['final_positive_prompt']


def test_trusted_adapter_registry_enforces_workspace_ownership_and_rejects_secrets(environment):
    e=environment;source=e.source()
    data=json.loads(e.registry.read_text())
    data['kasia-adapter']['workspace_id']='other';e.registry.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='Workspace'):renderer.prepare(e.db,source)
    data['kasia-adapter']['workspace_id']='w';data['kasia-adapter']['api_key']='must-not-store'
    e.registry.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='credentials'):renderer.prepare(e.db,source)
    e.queue.assert_not_called()


def test_revocation_during_prompt_planning_blocks_the_actual_comfy_write(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill())
    batch=e.planner.return_value
    def revoke(*args,**kwargs):
        with e.factory() as other:
            current=identities.get(other,e.ctx,e.identity.id)
            edit(other,e.ctx,current,visual_authorization='REVOKED')
        return batch
    e.planner.side_effect=revoke;drain(e.db)
    assert stills.media_job(e.db,child).status=='FAILED'
    e.queue.assert_not_called()
    assert e.db.scalar(select(ArtifactAsset)) is None


def test_cancelled_result_keeps_received_asset_without_resurrecting_review(environment):
    e=environment;source=e.source()
    child=stills.enqueue(e.db,e.ctx,source,stills.GenerateStill());drain(e.db)
    move(e.db,e.ctx,child,'CANCELLED')
    autonomy.collect_external(e.db,operator_only=True);drain(e.db)
    assert child.status=='CANCELLED' and len(e.db.scalars(select(ArtifactAsset)).all())==1
    assert e.db.scalar(select(ReviewOption)) is None
    assert e.db.scalar(select(Post)) is None
