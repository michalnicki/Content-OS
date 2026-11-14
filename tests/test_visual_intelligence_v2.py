import copy
import json
from datetime import datetime
from unittest.mock import Mock

import pytest
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.models import (Asset, AssetVisualEvaluation, ArtifactAsset, ContentItem, ContentSession, EditorialSlot,
                        Post, ProductionArtifact, Profile, ReviewOption, SlotAsset, VisualRubric, Workspace)
from app.services import (ai_quality, db_migrations, generative_qa, library_indexer, quality_orchestrator,
                          visual_intelligence as vi, visual_rubrics as rubrics)
from app.services.tenancy import TenantContext, TenantAccessDenied
from test_asset_intelligence_queue import make_db


def result():
    from pathlib import Path
    return json.loads((Path(__file__).parent/'fixtures'/'visual_intelligence_v2.json').read_text())


@pytest.fixture
def env(tmp_path,monkeypatch):
    db,engine=make_db(tmp_path)
    path=tmp_path/'dreamy.png';Image.new('RGB',(800,800),(180,160,120)).save(path)
    asset=Asset(profile_id='p',path=str(path),filename='dreamy.png',media_type='image',content_hash='original')
    db.add(asset);db.commit()
    monkeypatch.setenv('CONTENT_OS_VISION_MODEL','fixture-vision')
    monkeypatch.setenv('CONTENT_OS_VISION_MODEL_VERSION','build-1')
    monkeypatch.setattr(library_indexer.embedding_service,'available',lambda:False)
    monkeypatch.setattr(library_indexer.fingerprint_service,'ensure',lambda *a,**k:None)
    data=dict(subject='portrait food preparation',tags=['portrait','food'],composition_score=90.,aesthetic_score=90.,
              publishability_score=90.,issues=[],suggested_formats=['photo'],visual_evaluation=result())
    response=Mock();response.json.side_effect=lambda:{'output':[dict(type='message',content=json.dumps(data))]}
    post=Mock(return_value=response);monkeypatch.setattr(ai_quality.httpx,'post',post)
    from app.services import meta_api
    transport=Mock(side_effect=AssertionError('Visual evaluation cannot call publishing provider'))
    monkeypatch.setattr(meta_api,'_request',transport)
    yield db,engine,asset,post,data,TenantContext('u','w','owner'),transport
    db.close();engine.dispose()


def evaluate(env,**kwargs):
    db,_,asset,*_=env
    value=vi.assess(db,asset,**kwargs);vi.apply_result(asset,value);db.commit()
    return value


def test_evaluation_is_durable_and_replay_reuses_one_model_call(env):
    db,engine,asset,post,_,ctx,transport=env
    first=evaluate(env)
    assert not first['cached'] and first['visual_evaluation']['current']
    assert first['overall_score']>85 and asset.ai_score==first['overall_score']
    assert json.loads(asset.tags)['quality_version']==1
    assert json.loads(asset.tags)['vision']['subject']=='portrait food preparation'
    aid=asset.id;receipt=first['visual_evaluation']['id'];db.close()
    with sessionmaker(engine)() as restarted:
        current=restarted.get(Asset,aid)
        again=vi.assess(restarted,current)
        assert again['cached'] and again['visual_evaluation']['id']==receipt
        assert vi.detail(restarted,ctx,aid)['evaluation']['current']
        assert len(restarted.scalars(select(AssetVisualEvaluation)).all())==1
    post.assert_called_once();transport.assert_not_called()


@pytest.mark.parametrize('change',['asset_hash','rubric_version','model_version','model_id','profile_context','generation_workflow'])
def test_material_changes_invalidate_without_overwriting_history(env,monkeypatch,change):
    db,_,asset,post,data,ctx,_=env
    old=evaluate(env)['visual_evaluation']
    if change=='asset_hash':asset.content_hash='changed-hash'
    elif change=='rubric_version':
        newer=copy.deepcopy(rubrics.RUBRICS['GENERAL_PHOTO']);newer['version']=2
        monkeypatch.setitem(rubrics.RUBRICS,'GENERAL_PHOTO',newer)
    elif change=='model_version':monkeypatch.setenv('CONTENT_OS_VISION_MODEL_VERSION','build-2')
    elif change=='model_id':monkeypatch.setenv('CONTENT_OS_VISION_MODEL','different-vision')
    elif change=='profile_context':db.get(Profile,'p').description='Dreamy editorial portraits'
    else:
        tags=json.loads(asset.tags);tags['generation']={'workflow':{'id':'fixed','version':'new-hash'}};asset.tags=json.dumps(tags)
    db.commit()
    assert vi.current(db,asset) is None
    stale=vi.detail(db,ctx,asset.id)['evaluation'];assert stale['id']==old['id'] and not stale['current']
    newer=evaluate(env)['visual_evaluation']
    assert newer['fingerprint']!=old['fingerprint'] and newer['id']!=old['id']
    assert db.get(AssetVisualEvaluation,old['id']).fingerprint==old['fingerprint']
    assert len(vi.detail(db,ctx,asset.id)['history'])==2 and post.call_count==2


def test_rubric_contract_is_immutable_and_context_specific(env,monkeypatch):
    db,_,asset,post,_,ctx,_=env
    first=evaluate(env)
    second=evaluate(env,rubric_id='SOCIAL_COVER')
    assert first['visual_evaluation']['fingerprint']!=second['visual_evaluation']['fingerprint']
    assert len(db.scalars(select(VisualRubric)).all())==2
    changed=copy.deepcopy(rubrics.RUBRICS['GENERAL_PHOTO']);changed['weights']['artistic_execution']=.4
    monkeypatch.setitem(rubrics.RUBRICS,'GENERAL_PHOTO',changed)
    with pytest.raises(ValueError,match='version bump'):vi.assess(db,asset,rubric_id='GENERAL_PHOTO')
    assert post.call_count==2


def test_technical_observation_is_not_an_artistic_or_use_failure(env):
    value=evaluate(env);structured=value['visual_evaluation']['result']
    assert structured['technical_cleanliness']==34
    assert structured['artistic_execution']==88 and structured['artistic_coherence']==91
    assert structured['artistic_intent']['confidence']==.86
    assert structured['suitability']['EDITORIAL']-structured['suitability']['PRODUCT_DETAIL']==69
    assert not structured['hard_failures'] and value['overall_score']>85
    worse=copy.deepcopy(structured);worse['technical_cleanliness']=0.
    worse['technical_observations'][0]['cleanliness_score']=0.
    assert rubrics.compatibility_score(worse,rubrics.definition('GENERAL_PHOTO'))==value['overall_score']
    prompt=env[3].call_args.kwargs['json']['input'][0]['content']
    assert 'never automatic failures' in prompt and 'uncertain' in prompt and 'STILL_IMAGE' in prompt


@pytest.mark.parametrize('fault',['certainty','unknown_hard_failure','requirement_without_brief','temporal_claim','validated_identity','nonfinite','missing_confidence','extra_rule'])
def test_invalid_or_overclaimed_model_evidence_is_rejected(env,fault):
    db,_,asset,post,data,*_=env
    value=data['visual_evaluation']
    if fault=='certainty':value['artistic_intent']['confidence']=1.
    elif fault=='unknown_hard_failure':value['hard_failures']=[dict(code='LOW_SHARPNESS',evidence='Soft focus')]
    elif fault=='requirement_without_brief':value['hard_failures']=[dict(code='REQUIRED_PRODUCT_MISSING',evidence='No product',requirement_id='invented')]
    elif fault=='temporal_claim':value['analysis_scope']='TEMPORAL'
    elif fault=='validated_identity':value['identity_validation']='VALIDATED'
    elif fault=='nonfinite':value['artistic_execution']=float('nan')
    elif fault=='missing_confidence':value['artistic_intent'].pop('confidence')
    else:value['publish']=True
    with pytest.raises(ValueError):vi.assess(db,asset)
    assert db.scalar(select(AssetVisualEvaluation)) is None


def test_corrupt_media_persists_explicit_decoder_failure_without_model(env):
    db,_,asset,post,*_=env
    from pathlib import Path
    Path(asset.path).write_bytes(b'not an image')
    value=evaluate(env)
    receipt=value['visual_evaluation']
    assert receipt['result']['hard_failures'][0]['code']=='UNREADABLE_MEDIA'
    assert receipt['model_id']=='Pillow' and receipt['provenance']['evaluator']=='deterministic_decoder'
    assert value['overall_score']==0 and receipt['result']['artistic_intent']['confidence']==0
    assert vi.assess(db,asset)['cached'];post.assert_not_called()


def test_explicit_brief_intent_and_required_product_are_auditable(env):
    db,_,asset,_,data,ctx,_=env
    item=ContentItem(workspace_id='w',profile_id='p',item_key='production',title='Editorial portrait');db.add(item);db.flush()
    artifact=ProductionArtifact(workspace_id='w',profile_id='p',content_item_id=item.id,artifact_key='brief',artifact_type='PHOTO_BRIEF',title='Dreamy portrait',
        payload_json=json.dumps({'text':'Use intentional soft focus. Include the product.','requirements':['Product must be visible.']}))
    db.add(artifact);db.flush();db.add(ArtifactAsset(artifact_id=artifact.id,asset_id=asset.id));db.commit()
    value=data['visual_evaluation']
    value['artistic_intent'].update(status='EXPLICIT',confidence=1.,basis='BRIEF',evidence='Production brief explicitly requests soft focus.')
    value['hard_failures']=[dict(code='REQUIRED_PRODUCT_MISSING',requirement_id=f'{artifact.id}-0',evidence='Required product not visible.')]
    receipt=evaluate(env)['visual_evaluation']
    assert receipt['compatibility_score']==0
    stored=json.loads(db.get(AssetVisualEvaluation,receipt['id']).context_json)
    assert stored['requirements'][0]['id']==f'{artifact.id}-0'
    assert db.scalar(select(Post)) is None and db.scalar(select(ReviewOption)) is None


def test_generated_media_provenance_and_qa_stay_separate(env,monkeypatch):
    db,_,asset,post,_,ctx,transport=env
    asset.source='comfyui';asset.tags=json.dumps({'generation':{'identity':{'identity_profile_id':1,'identity_revision':2,'identity_validation':'NOT_VALIDATED'},'fingerprint':'generated-work'}})
    db.commit()
    value=evaluate(env)
    assert value['visual_evaluation']['result']['identity_validation']=='NOT_VALIDATED'
    assert json.loads(asset.tags)['generation']['fingerprint']=='generated-work'
    session=ContentSession(profile_id='p',kind='content_run');db.add(session);db.flush()
    slot=EditorialSlot(profile_id='p',session_id=session.id,scheduled_for=datetime.utcnow(),slot_key='qa',theme='portrait food',media_query='food',format='photo')
    db.add(slot);db.flush();db.add(SlotAsset(slot_id=slot.id,profile_id='p',asset_id=asset.id));db.commit()
    monkeypatch.setattr(generative_qa,'available',lambda:True)
    generated=Mock(return_value={'hard_reject':True,'score':0.,'identity_validation':'NOT_VALIDATED'})
    monkeypatch.setattr(generative_qa,'assess_generated',generated)
    outcome=quality_orchestrator.build_review_candidates(db,slot,'Food photography')
    assert outcome['options']==0 and slot.status=='QUALITY_GAP'
    generated.assert_called_once();post.assert_called_once()
    assert db.scalar(select(Post)) is None and db.scalar(select(ReviewOption)) is None
    transport.assert_not_called()


def test_queue_uses_existing_index_state_and_reuses_receipt(env):
    db,_,asset,post,data,ctx,_=env
    # A v1 record is not mass re-evaluated, but an explicit v2 request upgrades it.
    asset.ai_score=60.;asset.tags=json.dumps({'quality_version':1,'vision':{'subject':'food','tags':['food']}});asset.index_status='DONE';db.commit()
    assert library_indexer.process_batch(db,'p')['processed']==0
    assert vi.request(db,ctx,asset.id,'GENERAL_PHOTO')['queued']
    assert vi.request(db,ctx,asset.id,'GENERAL_PHOTO')['queued']
    assert library_indexer.process_batch(db,'p')['processed']==1
    assert asset.index_status=='DONE' and asset.ai_score>85
    assert vi.request(db,ctx,asset.id,'GENERAL_PHOTO')['cached']
    assert len(db.scalars(select(AssetVisualEvaluation)).all())==1
    post.assert_called_once()


def test_malformed_v2_retries_in_existing_index_budget(env):
    db,_,asset,post,data,*_=env
    data['visual_evaluation'].pop('artistic_coherence')
    for attempt in range(1,4):
        outcome=library_indexer.process_batch(db,'p',1)
        assert outcome['errors'][0]['attempts']==attempt
        asset.index_not_before=None;db.commit()
    assert asset.index_status=='ERROR' and post.call_count==3
    assert db.scalar(select(AssetVisualEvaluation)) is None


def test_video_contract_can_represent_future_motion_without_running_it(env):
    db,_,asset,post,_,ctx,_=env
    future=result();future.update(media_scope='VIDEO',analysis_scope='TEMPORAL')
    future['technical_observations'][0].update(property='camera_motion',observation='Intentional handheld movement',segment={'start_ms':0,'end_ms':1200})
    assert rubrics.Evaluation.model_validate(future).model_dump()['analysis_scope']=='TEMPORAL'
    with pytest.raises(ValueError,match='still images'):rubrics.validate(future,{},rubrics.definition('GENERAL_PHOTO'))
    asset.media_type='video';db.commit()
    state=vi.detail(db,ctx,asset.id)
    assert not state['supported'] and state['temporal_analysis']=='NOT_IMPLEMENTED'
    with pytest.raises(ValueError,match='still images'):vi.request(db,ctx,asset.id,'GENERAL_PHOTO')
    post.assert_not_called()


def test_cross_workspace_detail_and_queue_are_rejected(env):
    db,_,asset,post,_,ctx,_=env
    evaluate(env)
    foreign=TenantContext('u','other','owner')
    with pytest.raises(TenantAccessDenied):vi.detail(db,foreign,asset.id)
    with pytest.raises(TenantAccessDenied):vi.request(db,foreign,asset.id,'GENERAL_PHOTO')
    with pytest.raises(TenantAccessDenied):vi.request(db,TenantContext('u','w','viewer'),asset.id,'GENERAL_PHOTO')
    post.assert_called_once()


def test_additive_migration_preserves_existing_asset_and_seeds_only_three_rubrics(env):
    db,engine,asset,*_=env
    aid=asset.id;db.close()
    with engine.begin() as conn:
        conn.execute(text('DROP TABLE asset_visual_evaluations'));conn.execute(text('DROP TABLE visual_rubrics'))
        conn.execute(text('ALTER TABLE assets DROP COLUMN visual_rubric_id'))
        conn.execute(text('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,name TEXT,applied_at TEXT)'))
        for version in range(1,13):conn.execute(text("INSERT INTO schema_migrations VALUES (:v,'existing','previous')"),{'v':version})
    assert db_migrations.apply(engine)['applied']==[13,14,15,16,17,18,19]
    assert db_migrations.apply(engine)['applied']==[]
    with sessionmaker(engine)() as restored:
        assert restored.get(Asset,aid).content_hash=='original'
        assert restored.get(Asset,aid).visual_rubric_id is None
        assert len(restored.scalars(select(VisualRubric)).all())==3


def test_api_isolation_and_quality_library_compatibility(env,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    db,engine,asset,post,data,ctx,transport=env
    evaluate(env)
    db.add(Workspace(id='foreign',name='Foreign',slug='foreign'));db.flush()
    db.add(Profile(id='foreign-profile',workspace_id='foreign',name='Foreign'))
    db.flush();foreign=Asset(profile_id='foreign-profile',path='foreign.png',filename='foreign.png',content_hash='foreign')
    db.add(foreign);db.commit()
    factory=sessionmaker(engine)
    monkeypatch.setattr(main,'SessionLocal',factory);monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false');monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            rows=client.get('/api/assets?profile_id=p').json()
            assert rows[0]['ai_score']>85 and isinstance(rows[0]['tags'],str)
            quality=client.get(f'/api/quality/{asset.id}').json()
            assert quality['analyzed'] and quality['quality']['quality_version']==1
            assert quality['visual_intelligence']['evaluation']['current']
            rubrics_response=client.get('/api/visual-intelligence/rubrics')
            assert len(rubrics_response.json())==3
            assert client.get(f'/api/assets/{asset.id}/visual-evaluation').status_code==200
            assert client.post(f'/api/assets/{asset.id}/visual-evaluation').json()['cached']
            assert client.post(f'/api/assets/{asset.id}/visual-evaluation?rubric_id=ARBITRARY').status_code==409
            for method in ('get','post'):
                assert getattr(client,method)(f'/api/assets/{foreign.id}/visual-evaluation').status_code==404
            assert client.get(f'/api/assets/{asset.id}/visual-evaluation',headers={'X-Workspace-ID':'foreign'}).status_code==404
    finally:main.app.dependency_overrides.clear()
    assert db.scalar(select(Post)) is None and db.scalar(select(ReviewOption)) is None
    transport.assert_not_called()


def test_drive_thumbnail_uses_existing_resolver_and_preserves_source_dimensions(env,monkeypatch):
    db,_,asset,post,data,ctx,_=env
    original=asset.path
    asset.source='google_drive';asset.path='drive:owned-file'
    asset.tags=json.dumps({'source_meta':{'width':6000,'height':4000}});db.commit()
    thumbnail=Mock(return_value=__import__('pathlib').Path(original))
    monkeypatch.setattr(ai_quality.google_drive_api,'thumbnail_file',thumbnail)
    receipt=evaluate(env)['visual_evaluation']
    assert receipt['provenance']['analysis_source']=='drive_thumbnail'
    assert receipt['measured_technical']['width']==6000
    assert receipt['measured_technical']['analyzed_width']==800
    thumbnail.assert_called_once_with('owned-file');post.assert_called_once()


@pytest.mark.parametrize('change',['asset','profile'])
def test_concurrent_input_change_does_not_commit_a_stale_evaluation(env,change):
    db,engine,asset,post,data,*_=env
    vi.ensure_rubric(db,rubrics.definition('GENERAL_PHOTO'));db.commit()
    def respond():
        with sessionmaker(engine)() as writer:
            if change=='asset':writer.get(Asset,asset.id).content_hash='concurrent-change'
            else:writer.get(Profile,'p').description='New context'
            writer.commit()
        return {'output':[{'type':'message','content':json.dumps(data)}]}
    post.return_value.json.side_effect=respond
    with pytest.raises(ValueError,match='inputs changed'):vi.assess(db,asset)
    assert db.scalar(select(AssetVisualEvaluation)) is None


def test_unsupported_style_intent_and_inactive_rubric_do_not_become_current_evidence(env):
    db,_,asset,post,data,ctx,_=env
    data['visual_evaluation']['artistic_intent'].update(status='EXPLICIT',confidence=1.,basis='STYLE_METADATA')
    asset.tags=json.dumps({'generation':{'fingerprint':'metadata-is-not-style-evidence'}});db.commit()
    with pytest.raises(ValueError,match='style metadata'):vi.assess(db,asset)
    data['visual_evaluation']=result()
    evaluate(env)
    db.get(VisualRubric,('GENERAL_PHOTO',1)).active=False;db.commit()
    assert vi.current(db,asset) is None
    with pytest.raises(ValueError,match='inactive'):vi.assess(db,asset)
    assert not vi.detail(db,ctx,asset.id)['evaluation']['current']


def test_restart_after_evaluation_commit_before_asset_projection_reuses_work(env):
    db,engine,asset,post,*_=env
    receipt=vi.assess(db,asset)['visual_evaluation']['id']
    aid=asset.id;db.commit()
    assert asset.ai_score is None and not json.loads(asset.tags)
    db.close()
    with sessionmaker(engine)() as restarted:
        outcome=library_indexer.process_batch(restarted,'p',1)
        restored=restarted.get(Asset,aid)
        assert outcome['processed']==1 and restored.index_status=='DONE'
        assert json.loads(restored.tags)['visual_intelligence']['id']==receipt
        assert len(restarted.scalars(select(AssetVisualEvaluation)).all())==1
    post.assert_called_once()
