import json
from unittest.mock import Mock

import pytest
from sqlalchemy import select, text

from app.models import Asset, ArtifactAsset, ArtifactEvent, ContentItem, ContentSession, EditorialSlot, PipelineJob, Post, ProductionArtifact, ReviewOption, SlotAsset, VideoProject, VideoProjectHistory, Workspace, WorkspaceMember, User
from app.services import content_runs, production_artifacts as production, review_service, video_projects
from app.services.tenancy import TenantAccessDenied, TenantContext
from test_content_runs import setup, drain


def generated_request(kind='SCRIPT',count=5,key='scripts'):
    return content_runs.RunRequest(target_profile_ids=['p'],brief='Prepare 5 Reel scripts for next month',target_count=count,horizon_days=30,output_type=kind,request_key=key)


def model(monkeypatch):
    original=production.httpx.post
    def complete(url,**kwargs):
        user=json.loads(kwargs['json']['messages'][-1]['content'])
        if 'indices' not in user:return original(url,**kwargs)
        response=Mock()
        response.json.return_value={'choices':[{'message':{'content':json.dumps({'items':[{'index':i,'title':f'food {i}','payload':{'text':f'Introduce dish {i}; show ingredients, demonstrate preparation, finish with serving suggestion.','shots':[{'shot_number':1,'subject':'food','action':'prepare and serve','duration':15}]}} for i in user['indices']]})}}]}
        return response
    mocked=Mock(side_effect=complete)
    monkeypatch.setattr(production.httpx,'post',mocked)
    return mocked


def make(db,ctx,**kwargs):
    return production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key=kwargs.pop('artifact_key','manual'),artifact_type=kwargs.pop('artifact_type','SCRIPT'),title='food',payload={'text':'Show the food preparation and final serving.'},**kwargs))


def move(db,ctx,row,status,blocker=''):
    return production.transition(db,ctx,row,production.ArtifactTransition(status=status,revision=row.revision,blocker=blocker))


def final_artifact(db,ctx):
    script=make(db,ctx)
    for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):move(db,ctx,script,status)
    row=make(db,ctx,artifact_key='final',artifact_type='FINAL_MEDIA',parent_id=script.id)
    for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):move(db,ctx,row,status)
    production.attach(db,ctx,row,1)
    for status in ('MEDIA_RECEIVED','READY_FOR_REVIEW'):move(db,ctx,row,status)
    return script,row


def test_run_produces_five_scripts_without_posts_or_calendar_slots(setup,monkeypatch):
    db,factory,ctx=setup
    lm=model(monkeypatch)
    req=generated_request()
    run=content_runs.create(db,ctx,req);drain(db)
    result=content_runs.describe(db,run)
    assert result['artifact_count']==5 and result['review_ready']==0
    assert run.status=='WAITING_FOR_HUMAN'
    assert db.scalar(select(Post)) is None
    assert db.scalar(select(EditorialSlot)) is None
    assert db.scalar(select(ReviewOption)) is None
    rows=db.scalars(select(ProductionArtifact)).all()
    assert all(r.artifact_type=='SCRIPT' and r.status=='READY_FOR_APPROVAL' for r in rows)
    assert all(json.loads(r.payload_json)['shots'][0]['subject']=='food' for r in rows)
    ids=[r.id for r in rows];rid=run.id
    assert content_runs.create(db,ctx,req).id==rid
    # Simulate interruption after outputs commit, before the worker receipt.
    job=db.scalar(select(PipelineJob).where(PipelineJob.job_type=='ARTIFACT_PLAN'))
    job.status='RUNNING';db.commit();db.close();db=factory()
    content_runs.recover(db);drain(db)
    assert [r.id for r in db.scalars(select(ProductionArtifact)).all()]==ids
    assert len(db.scalars(select(ContentItem)).all())==5
    assert lm.call_count==1
    db.close()


@pytest.mark.parametrize('kind',['PHOTO_BRIEF','VIDEO_BRIEF'])
def test_run_creates_three_shoot_briefs(setup,monkeypatch,kind):
    db,_,ctx=setup;model(monkeypatch)
    run=content_runs.create(db,ctx,generated_request(kind,3,kind));drain(db)
    assert content_runs.describe(db,run)['artifact_count']==3
    assert all(a.artifact_type==kind for a in db.scalars(select(ProductionArtifact)).all())
    assert db.scalar(select(Post)) is None


def test_lifecycle_idempotent_attachment_and_lineage_survive_restart(setup):
    db,factory,ctx=setup
    script,row=final_artifact(db,ctx)
    before=db.scalar(select(ArtifactEvent.id).where(ArtifactEvent.artifact_id==row.id).order_by(ArtifactEvent.id.desc()))
    production.attach(db,ctx,row,1) # Existing link is a no-op even after freezing.
    move(db,ctx,row,'READY_FOR_REVIEW')
    assert db.scalar(select(ArtifactEvent.id).where(ArtifactEvent.artifact_id==row.id).order_by(ArtifactEvent.id.desc()))==before
    with pytest.raises(ValueError):move(db,ctx,row,'APPROVED')
    assert len(db.scalars(select(ArtifactAsset)).all())==1
    sid,rid=script.id,row.id;db.close();db=factory()
    assert db.get(ProductionArtifact,rid).parent_id==sid
    assert db.get(ProductionArtifact,sid).status=='TO_PRODUCE'
    assert db.get(ProductionArtifact,rid).status=='READY_FOR_REVIEW'
    db.close()


def test_final_media_handoff_uses_existing_qa_copy_review_idempotently(setup):
    db,factory,ctx=setup
    source,row=final_artifact(db,ctx)
    production.handoff(db,ctx,row,production.ReviewHandoff(platform='instagram'))
    sid=row.slot_id
    assert row.status=='QA_PENDING'
    assert db.scalar(select(ReviewOption)) is None
    assert db.scalar(select(Post)) is None
    drain(db)
    assert row.status=='REVIEW'
    groups=review_service.feed(db,'p')['items']
    assert any(g.get('slot_id')==sid for g in groups)
    options=db.scalars(select(ReviewOption.id)).all()
    production.handoff(db,ctx,row,production.ReviewHandoff(platform='instagram'));drain(db)
    assert db.scalars(select(ReviewOption.id)).all()==options
    assert len(db.scalars(select(SlotAsset)).all())==1
    assert db.scalar(select(Post)) is None
    assert source.status=='TO_PRODUCE'


def test_foreign_artifacts_references_assets_and_lineage_are_rejected(setup):
    from app.models import Asset
    db,_,ctx=setup
    row=make(db,ctx)
    other=TenantContext(user_id='other-user',workspace_id='other',role='owner')
    with pytest.raises(TenantAccessDenied):production.get(db,other,row.id)
    foreign=Asset(profile_id='other',source='local_folder',path='/tmp/foreign.jpg',filename='foreign.jpg',content_hash='foreign',media_type='image')
    db.add(foreign);db.commit()
    with pytest.raises(TenantAccessDenied):production.attach(db,ctx,row,foreign.id)
    with pytest.raises(TenantAccessDenied):production.create(db,other,production.ArtifactCreate(profile_id='other',artifact_key='child',artifact_type='SHOT_LIST',title='Foreign',parent_id=row.id))
    with pytest.raises(ValueError):content_runs.create(db,ctx,generated_request().model_copy(update={'production_spec':production.ProductionSpec(identity_ref={'id':'avatar','workspace_id':'other'})}))
    assert db.scalar(select(ArtifactAsset)) is None


def test_rejected_or_unfinished_artifact_cannot_enter_review(setup):
    db,_,ctx=setup
    row=make(db,ctx)
    with pytest.raises(ValueError):production.handoff(db,ctx,row,production.ReviewHandoff())
    move(db,ctx,row,'READY_FOR_APPROVAL');move(db,ctx,row,'REJECTED')
    with pytest.raises(ValueError):move(db,ctx,row,'APPROVED')
    with pytest.raises(ValueError):production.handoff(db,ctx,row,production.ReviewHandoff())
    assert db.scalar(select(Post)) is None
    assert db.scalar(select(ReviewOption)) is None


def test_qa_failure_preserves_source_and_requires_new_media_revision(setup,monkeypatch):
    from app.models import Asset
    db,_,ctx=setup
    source,row=final_artifact(db,ctx)
    db.get(Asset,1).path='/tmp/missing-final-file.png';db.commit()
    production.handoff(db,ctx,row,production.ReviewHandoff());drain(db)
    assert row.status=='BLOCKED' and row.blocker
    assert source.status=='TO_PRODUCE' and json.loads(source.payload_json)['text']
    assert db.scalar(select(Post)) is None
    with pytest.raises(ValueError):production.attach(db,ctx,row,2)


def test_model_failure_does_not_fabricate_scripts(setup,monkeypatch):
    db,_,ctx=setup
    monkeypatch.delenv('CONTENT_OS_PLANNER_MODEL',raising=False)
    run=content_runs.create(db,ctx,generated_request());drain(db)
    assert run.status=='ERROR'
    assert content_runs.describe(db,run)['gap_count']==5
    assert db.scalar(select(ProductionArtifact)) is None


def test_identity_renderer_and_structured_shot_metadata_are_declarative(setup):
    db,_,ctx=setup
    spec=production.ProductionSpec(identity_ref={'id':'owner-avatar','version':2,'workspace_id':'w'},production_mode='CHARACTER_REPLACEMENT',renderer='future-renderer',renderer_version='candidate',voice_ref='authorized-voice-ref',reference_asset_ids=[1],character_replacement=True)
    req=production.ArtifactCreate(profile_id='p',artifact_key='identity',artifact_type='VIDEO_BRIEF',title='Owner video',production_spec=spec,payload={'text':'Record the performance','shots':[{'shot_number':1,'subject':'Owner','action':'Demonstrate recipe','camera_motion':'static','start_state':'ingredients','end_state':'dish','duration':15,'audio':'voice','reference_asset_ids':[1]}]})
    row=production.create(db,ctx,req)
    assert production.serialize(db,row)['production_spec']['identity_ref']['id']=='owner-avatar'
    assert row.status=='DRAFT' and db.scalar(select(PipelineJob)) is None


def test_api_tenancy_for_listing_detail_mutation_attachment_and_handoff(setup,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.models import User, Workspace, WorkspaceMember
    db,factory,ctx=setup
    model(monkeypatch)
    db.add_all([User(id='u',email='u@example.invalid',display_name='U'),User(id='v',email='v@example.invalid',display_name='V'),
        Workspace(id='w',name='W',slug='w'),Workspace(id='other',name='Other',slug='other')]);db.flush()
    db.add(WorkspaceMember(user_id='u',workspace_id='w',role='owner'));db.commit()
    other=TenantContext(user_id='v',workspace_id='other',role='owner')
    foreign=production.create(db,other,production.ArtifactCreate(profile_id='other',artifact_key='foreign',artifact_type='SCRIPT',title='Secret',payload={'text':'Private'}))
    fid=foreign.id
    own=make(db,ctx)
    monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false');monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    monkeypatch.setattr(main,'SessionLocal',factory);monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            rows=client.get('/api/production/artifacts').json()
            assert all(row['workspace_id']=='w' for row in rows) and len(rows)==1
            assert client.get('/api/production/artifacts?profile_id=other').status_code==404
            assert client.get(f'/api/production/artifacts/{fid}').status_code==404
            assert client.patch(f'/api/production/artifacts/{fid}',json={'revision':1,'title':'Hijack','payload':{}}).status_code==404
            assert client.post(f'/api/production/artifacts/{fid}/transition',json={'revision':1,'status':'READY_FOR_APPROVAL'}).status_code==404
            assert client.post(f'/api/production/artifacts/{fid}/assets/1').status_code==404
            assert client.post(f'/api/production/artifacts/{fid}/review',json={}).status_code==404
            assert client.post('/api/content-runs',json={'target_profile_ids':['other'],'brief':'Scripts','target_count':5,'output_type':'SCRIPT','request_key':'forbidden'}).status_code==404
            assert client.post('/api/production/artifacts',json={'profile_id':'other','artifact_key':'bad','artifact_type':'SCRIPT','title':'Bad'}).status_code==404
            # Healthy operator API path and idempotent explicit Asset association.
            detail=client.get(f'/api/production/artifacts/{own.id}').json()
            assert detail['history'][0]['action']=='CREATE'
            response=client.post(f'/api/production/artifacts/{own.id}/assets/1')
            assert response.status_code==200,response.text
            repeat=client.post(f'/api/production/artifacts/{own.id}/assets/1').json()
            assert len(repeat['assets'])==1
            request=generated_request(key='api-scripts').model_dump(mode='json')
            created=client.post('/api/content-runs',json=request)
            assert created.status_code==200,created.text
            run_id=created.json()['id'];drain(db)
            result=client.get(f'/api/content-runs/{run_id}').json()
            assert result['artifact_count']==5 and result['review_ready']==0
            assert client.post('/api/content-runs',json=request).json()['id']==run_id
            assert db.scalar(select(Post)) is None
    finally:main.app.dependency_overrides.clear()


def test_partial_model_batch_retains_completed_artifacts_on_retry(setup,monkeypatch):
    db,_,ctx=setup
    original=model(monkeypatch)
    complete=production.httpx.post
    calls=0
    def partial(url,**kwargs):
        nonlocal calls
        user=json.loads(kwargs['json']['messages'][-1]['content'])
        if 'indices' in user:
            calls+=1
            response=complete(url,**kwargs)
            if calls==1:
                data=json.loads(response.json()['choices'][0]['message']['content'])
                data['items']=data['items'][:3]
                response.json.return_value={'choices':[{'message':{'content':json.dumps(data)}}]}
            else:assert user['indices']==[4,5]
            return response
        return complete(url,**kwargs)
    monkeypatch.setattr(production.httpx,'post',partial)
    run=content_runs.create(db,ctx,generated_request());drain(db)
    assert content_runs.describe(db,run)['artifact_count']==5
    job=db.scalar(select(PipelineJob).where(PipelineJob.job_type=='ARTIFACT_PLAN'))
    assert job.attempts==2
    assert len(db.scalars(select(ArtifactEvent).where(ArtifactEvent.action=='GENERATE')).all())==5


def test_migration_is_additive_preserves_existing_rows_and_replays(tmp_path):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from app.database import Base
    from app.models import Profile
    from app.services import db_migrations
    engine=create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    new={'content_items','production_artifacts','artifact_assets','artifact_events','identity_profiles','identity_references','identity_availability','profile_identity_defaults','identity_revisions','video_projects'}
    Base.metadata.create_all(engine,tables=[t for t in Base.metadata.sorted_tables if t.name not in new])
    with Session(engine) as db:
        db.add(Profile(id='legacy',name='Legacy',workspace_id='w'))
        db.add(Post(profile_id='legacy',caption='Keep accepted work',status='DRAFT'));db.commit()
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY,name TEXT,applied_at TEXT)'))
        for n in range(1,11):
            conn.execute(text("INSERT INTO schema_migrations VALUES (:n,'existing','now')"),{'n':n})
    assert db_migrations.apply(engine)['applied']==[11,12,13,14,15,16,17,18,19]
    assert db_migrations.apply(engine)['applied']==[]
    with Session(engine) as db:
        assert db.scalar(select(Post)).caption=='Keep accepted work'
        assert db.get(Profile,'legacy').name=='Legacy'
        assert db.scalar(select(ProductionArtifact)) is None
        assert db.scalar(select(VideoProject)) is None
    engine.dispose()


def video_document(asset_id=None):
    document=video_projects.TimelineDocument().model_dump(mode='json')
    if asset_id is not None:
        document['tracks'][0]['clips'].append({'id':'clip-1','asset_id':asset_id,'start_frame':0,
            'duration_frames':30,'source_in_us':0,'source_out_us':1_000_000})
        document['tracks'][2]['captions'].append({'id':'caption-1','start_frame':0,'end_frame':30,
            'text':'Editable caption','line_breaks':[8]})
    return document


def video_asset(db,profile_id='p',media_type='video',content_hash='video'):
    row=Asset(profile_id=profile_id,source='local_folder',path=f'/media/{content_hash}.mp4',
        filename=f'{content_hash}.mp4',content_hash=content_hash,media_type=media_type)
    db.add(row);db.commit();return row


def create_video_project(db,ctx,key,document):
    item=ContentItem(workspace_id='w',profile_id='p',item_key=key,title='Video item')
    db.add(item);db.commit()
    return video_projects.create(db,ctx,video_projects.ProjectCreate(
        profile_id='p',content_item_id=item.id,title=key,
        document=video_projects.TimelineDocument.model_validate(document)))


def test_video_project_document_validation_and_durable_revision(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-project',title='Video item')
    db.add(item);db.commit()
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    assert document.canvas.fps_num==30 and document.tracks[0].clips[0].duration_frames==30
    row=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
        title='First cut',document=document))
    project_id=row.id
    saved=video_projects.update(db,ctx,project_id,video_projects.ProjectUpdate(revision=1,
        title='Edited first cut',document=document))
    assert saved.revision==2
    db.expire_all()
    assert json.loads(db.get(VideoProject,project_id).document_json)['tracks'][2]['captions'][0]['text']=='Editable caption'
    with pytest.raises(video_projects.ProjectConflict):
        video_projects.update(db,ctx,project_id,video_projects.ProjectUpdate(revision=1,
            title='Stale overwrite',document=video_projects.TimelineDocument()))


@pytest.mark.parametrize(('operation','expected_ids','expected_start'),[
    ({'op':'split_clip','clip_id':'clip-1','split_frame':15,'new_clip_id':'clip-split'},['clip-1','clip-2','clip-split'],0),
    ({'op':'trim_clip','clip_id':'clip-1','start_frame':5,'end_frame':25},['clip-1','clip-2'],5),
    ({'op':'move_clip','clip_id':'clip-1','start_frame':30},['clip-1','clip-2'],30),
    ({'op':'delete_clip','clip_id':'clip-1'},['clip-2'],None),
    ({'op':'ripple_delete','clip_id':'clip-1'},['clip-2'],30),
])
def test_video_project_timeline_operations_undo_redo_preserve_ids_and_monotonic_revision(
        setup,operation,expected_ids,expected_start):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate({'tracks':[
        {'id':'v1','type':'VIDEO','clips':[
            {'id':'clip-1','asset_id':asset.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1_000_000},
            {'id':'clip-2','asset_id':asset.id,'start_frame':60,'duration_frames':30,'source_in_us':0,'source_out_us':1_000_000}]},
        {'id':'a1','type':'AUDIO'},
        {'id':'captions','type':'CAPTION','captions':[{'id':'caption-1','start_frame':90,'end_frame':120,'text':'Later'}]},
    ]})
    project=create_video_project(db,ctx,'undo-'+operation['op'],document.model_dump(mode='json'))
    initial_title=project.title
    initial_document=json.loads(project.document_json)
    project=video_projects.execute_operation(db,ctx,project.id,
        video_projects.ProjectOperationRequest(revision=1,operation=operation))
    assert project.revision==2
    changed=json.loads(project.document_json)
    actual_clips=[clip for track in changed['tracks'] for clip in track['clips']]
    assert sorted(clip['id'] for clip in actual_clips)==sorted(expected_ids)
    if expected_start is not None:
        target_id='clip-2' if operation['op']=='ripple_delete' else 'clip-1'
        assert next(clip for clip in actual_clips if clip['id']==target_id)['start_frame']==expected_start
    status=video_projects.history_status(db,ctx,project.id)
    assert status=={'project_id':project.id,'revision':2,'can_undo':True,'can_redo':False}

    project=video_projects.undo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=2))
    assert project.revision==3 and project.title==initial_title
    assert json.loads(project.document_json)==initial_document
    assert video_projects.history_status(db,ctx,project.id)['can_redo'] is True
    project=video_projects.redo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=3))
    assert project.revision==4 and project.title==initial_title
    assert json.loads(project.document_json)==changed
    assert video_projects.history_status(db,ctx,project.id)['can_undo'] is True
    assert video_projects.history_status(db,ctx,project.id)['can_redo'] is False


@pytest.mark.parametrize(('clip_id','target_clip_id','position','expected'),[
    ('d','b','before',{'a':0,'d':50,'b':80,'c':130}),
    ('a','c','after',{'b':20,'c':70,'a':100,'d':150}),
    ('b','c','after',{'a':0,'c':70,'b':100,'d':150}),
])
def test_video_project_insert_clip_reorders_same_track_and_is_one_undoable_change(
        setup,clip_id,target_clip_id,position,expected):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate({'tracks':[{'id':'v1','type':'VIDEO','clips':[
        {'id':name,'asset_id':asset.id,'start_frame':start,'duration_frames':30,
         'source_in_us':100000,'source_out_us':1100000}
        for name,start in [('a',0),('b',50),('c',100),('d',150)]
    ]},{'id':'v2','type':'VIDEO'}]})
    project=create_video_project(db,ctx,f'insert-{clip_id}-{position}',document.model_dump(mode='json'))
    before=json.loads(project.document_json)
    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=1,operation={'op':'insert_clip','clip_id':clip_id,'target_clip_id':target_clip_id,'position':position}))
    assert project.revision==2
    changed=json.loads(project.document_json)
    clips={clip['id']:clip for track in changed['tracks'] for clip in track['clips']}
    assert {clip_id:clips[clip_id]['start_frame'] for clip_id in expected}==expected
    old_clips={clip['id']:clip for track in before['tracks'] for clip in track['clips']}
    for clip_id,clip in clips.items():
        assert (clip['asset_id'],clip['duration_frames'],clip['source_in_us'],clip['source_out_us'])==(
            old_clips[clip_id]['asset_id'],old_clips[clip_id]['duration_frames'],
            old_clips[clip_id]['source_in_us'],old_clips[clip_id]['source_out_us'])
    project=video_projects.undo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=2))
    assert project.revision==3 and json.loads(project.document_json)==before
    project=video_projects.redo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=3))
    assert project.revision==4 and json.loads(project.document_json)==changed


def test_video_project_insert_clip_noop_and_audio_caption_material_are_rejected_atomically(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    base={'tracks':[{'id':'v1','type':'VIDEO','clips':[
        {'id':'a','asset_id':asset.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1000000},
        {'id':'b','asset_id':asset.id,'start_frame':30,'duration_frames':30,'source_in_us':0,'source_out_us':1000000},
    ]},{'id':'v2','type':'VIDEO','clips':[{'id':'other','asset_id':asset.id,'start_frame':0,
        'duration_frames':30,'source_in_us':0,'source_out_us':1000000}]},
        {'id':'sound','type':'AUDIO'},{'id':'captions','type':'CAPTION'}]}
    project=create_video_project(db,ctx,'insert-noop',base)
    unchanged=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=1,operation={'op':'insert_clip','clip_id':'a','target_clip_id':'b','position':'before'}))
    assert unchanged.revision==1
    assert video_projects.history_status(db,ctx,project.id)=={'project_id':project.id,'revision':1,'can_undo':False,'can_redo':False}
    with pytest.raises(ValueError,match='same VIDEO track'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'insert_clip','clip_id':'a','target_clip_id':'other','position':'before'}))
    with pytest.raises(ValueError,match='cannot target the dragged clip'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'insert_clip','clip_id':'a','target_clip_id':'a','position':'before'}))
    with pytest.raises(ValueError,match='clip_id must identify exactly one clip'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'insert_clip','clip_id':'a','target_clip_id':'missing','position':'before'}))
    blocked={'tracks':[base['tracks'][0],{'id':'sound','type':'AUDIO','clips':[
        {'id':'audio','asset_id':asset.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1000000}]},
        {'id':'captions','type':'CAPTION','captions':[{'id':'caption','start_frame':0,'end_frame':30,'text':'sync'}]}]}
    blocked_project=create_video_project(db,ctx,'insert-blocked',blocked)
    with pytest.raises(ValueError,match='AUDIO or CAPTION'):
        video_projects.execute_operation(db,ctx,blocked_project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'insert_clip','clip_id':'a','target_clip_id':'b','position':'after'}))
    db.expire_all()
    assert db.get(VideoProject,project.id).revision==1


def test_video_project_insert_clip_keeps_ntsc_frame_positions_and_checks_revision_and_role(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate({
        'canvas':{'width':1080,'height':1920,'fps_num':30000,'fps_den':1001},
        'tracks':[{'id':'v1','type':'VIDEO','clips':[
            {'id':'first','asset_id':asset.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1001000},
            {'id':'middle','asset_id':asset.id,'start_frame':45,'duration_frames':30,'source_in_us':1001000,'source_out_us':2002000},
            {'id':'last','asset_id':asset.id,'start_frame':90,'duration_frames':30,'source_in_us':2002000,'source_out_us':3003000},
        ]},{'id':'a1','type':'AUDIO'}]})
    project=create_video_project(db,ctx,'insert-ntsc',document.model_dump(mode='json'))
    operation=video_projects.ProjectOperationRequest(revision=1,operation={
        'op':'insert_clip','clip_id':'last','target_clip_id':'first','position':'before'})
    with pytest.raises(video_projects.ProjectConflict):
        video_projects.execute_operation(db,ctx,project.id,operation.model_copy(update={'revision':2}))
    viewer=TenantContext(user_id='v',workspace_id='w',role='viewer')
    with pytest.raises(TenantAccessDenied):
        video_projects.execute_operation(db,viewer,project.id,operation)
    moved=video_projects.execute_operation(db,ctx,project.id,operation)
    assert moved.revision==2
    clips={clip.id:clip for clip in video_projects.TimelineDocument.model_validate_json(moved.document_json).tracks[0].clips}
    assert {clip_id:clip.start_frame for clip_id,clip in clips.items()}=={'last':0,'first':30,'middle':75}


def test_video_project_history_includes_put_and_survives_session_restart(setup):
    db,factory,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=create_video_project(db,ctx,'history-restart',document.model_dump(mode='json'))
    edited=document.model_copy(deep=True)
    edited.tracks[2].captions[0].text='Saved caption'
    updated=video_projects.update(db,ctx,project.id,video_projects.ProjectUpdate(
        revision=1,title='Renamed project',document=edited))
    assert updated.revision==2
    db.close()

    db=factory()
    restored=video_projects.undo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=2))
    assert restored.revision==3 and restored.title=='history-restart'
    assert json.loads(restored.document_json)==document.model_dump(mode='json')
    redone=video_projects.redo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=3))
    assert redone.revision==4 and redone.title=='Renamed project'
    assert json.loads(redone.document_json)==edited.model_dump(mode='json')
    db.close()


def test_video_project_new_put_after_undo_invalidates_redo_and_is_tenant_scoped(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=create_video_project(db,ctx,'history-branch',document.model_dump(mode='json'))
    updated=video_projects.update(db,ctx,project.id,video_projects.ProjectUpdate(
        revision=1,title='First edit',document=document))
    undone=video_projects.undo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=updated.revision))
    branched=video_projects.update(db,ctx,project.id,video_projects.ProjectUpdate(
        revision=undone.revision,title='New branch',document=document))
    assert branched.revision==4
    assert video_projects.history_status(db,ctx,project.id)['can_redo'] is False
    with pytest.raises(video_projects.ProjectConflict,match='No project history'):
        video_projects.redo(db,ctx,project.id,video_projects.HistoryActionRequest(revision=4))
    with pytest.raises(TenantAccessDenied):
        video_projects.history_status(db,TenantContext(user_id='v',workspace_id='other',role='owner'),project.id)
    with pytest.raises(TenantAccessDenied):
        video_projects.undo(db,TenantContext(user_id='u',workspace_id='w',role='viewer'),project.id,
            video_projects.HistoryActionRequest(revision=4))


def test_video_project_history_is_bounded_to_recent_changes(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=create_video_project(db,ctx,'history-limit',document.model_dump(mode='json'))
    for index in range(video_projects.HISTORY_LIMIT + 3):
        project=video_projects.update(db,ctx,project.id,video_projects.ProjectUpdate(
            revision=project.revision,title=f'Edit {index}',document=document))
    assert db.scalar(select(VideoProjectHistory.id).where(
        VideoProjectHistory.project_id==project.id).order_by(VideoProjectHistory.id.desc()).offset(
            video_projects.HISTORY_LIMIT)) is None
    for _ in range(video_projects.HISTORY_LIMIT):
        project=video_projects.undo(db,ctx,project.id,
            video_projects.HistoryActionRequest(revision=project.revision))
    assert video_projects.history_status(db,ctx,project.id)['can_undo'] is False


def test_video_project_history_write_failure_rolls_back_project_revision_and_state(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=create_video_project(db,ctx,'history-atomic',document.model_dump(mode='json'))
    db.execute(text("""CREATE TRIGGER fail_video_history BEFORE INSERT ON video_project_history
        BEGIN SELECT RAISE(ABORT, 'history insert failed'); END"""))
    db.commit()
    with pytest.raises(Exception,match='history insert failed'):
        video_projects.update(db,ctx,project.id,video_projects.ProjectUpdate(
            revision=1,title='Must roll back',document=document))
    db.rollback()
    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1 and unchanged.title=='history-atomic'
    assert json.loads(unchanged.document_json)==document.model_dump(mode='json')
    assert db.scalar(select(VideoProjectHistory.id).where(VideoProjectHistory.project_id==project.id)) is None


def test_video_project_rejects_invalid_timeline_and_foreign_assets(setup):
    db,_,ctx=setup
    video=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-invalid',title='Video item')
    db.add(item);db.commit()
    with pytest.raises(ValueError,match='greater than start_frame'):
        video_projects.Caption(id='bad',start_frame=10,end_frame=10,text='Bad')
    with pytest.raises(ValueError,match='unique'):
        video_projects.TimelineDocument.model_validate({**video_document(),'tracks':[
            {'id':'same','type':'VIDEO'},{'id':'same','type':'AUDIO'}]})
    image=video_asset(db,media_type='image',content_hash='image')
    with pytest.raises(ValueError,match='VIDEO clips'):
        video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
            title='Wrong type',document=video_projects.TimelineDocument.model_validate(video_document(image.id))))
    foreign=video_asset(db,profile_id='other',content_hash='foreign')
    with pytest.raises(TenantAccessDenied):
        video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
            title='Foreign asset',document=video_projects.TimelineDocument.model_validate(video_document(foreign.id))))
    bad_duration=video_document()
    bad_duration['tracks'][0]['clips'].append({'id':'bad-duration','asset_id':video.id,'start_frame':0,
        'duration_frames':28,'source_in_us':0,'source_out_us':1_000_000})
    with pytest.raises(ValueError,match='duration_frames'):
        video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
            title='Bad duration',document=video_projects.TimelineDocument.model_validate(bad_duration)))


def test_video_project_operations_are_frame_exact_for_ntsc_and_keep_identity(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-ops-ntsc',title='Video item')
    db.add(item);db.commit()
    document=video_projects.TimelineDocument.model_validate({
        'canvas':{'width':1080,'height':1920,'fps_num':30000,'fps_den':1001},
        'tracks':[
            {'id':'v1','type':'VIDEO','clips':[{'id':'original','asset_id':asset.id,'start_frame':0,
                'duration_frames':60,'source_in_us':0,'source_out_us':2_002_000}]},
            {'id':'v2','type':'VIDEO'}, {'id':'a1','type':'AUDIO'}],
    })
    project=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
        title='NTSC edit',document=document))
    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=1,operation={'op':'split_clip','clip_id':'original','split_frame':30,'new_clip_id':'split'}))
    assert project.revision==2
    first,second=video_projects.TimelineDocument.model_validate_json(project.document_json).tracks[0].clips
    assert first.id=='original' and second.id=='split'
    assert (first.duration_frames,second.start_frame,second.duration_frames)==(30,30,30)
    assert first.source_out_us==second.source_in_us==1_001_000

    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=2,operation={'op':'move_clip','clip_id':'split','start_frame':30,'target_track_id':'v2'}))
    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=3,operation={'op':'trim_clip','clip_id':'split','start_frame':35,'end_frame':55}))
    result=video_projects.TimelineDocument.model_validate_json(project.document_json)
    trimmed=result.tracks[1].clips[0]
    assert project.revision==4 and trimmed.id=='split'
    assert (trimmed.start_frame,trimmed.duration_frames)==(35,20)
    assert 0 < trimmed.source_in_us < trimmed.source_out_us < 2_002_000
    video_projects._validate_assets(db,'p',result)


def test_video_project_operations_reject_collisions_and_incompatible_tracks_atomically(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-ops-collision',title='Video item')
    db.add(item);db.commit()
    document=video_projects.TimelineDocument.model_validate({
        'tracks':[
            {'id':'v1','type':'VIDEO','clips':[
                {'id':'one','asset_id':asset.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1_000_000},
                {'id':'two','asset_id':asset.id,'start_frame':60,'duration_frames':30,'source_in_us':0,'source_out_us':1_000_000}]},
            {'id':'v2','type':'VIDEO'}, {'id':'a1','type':'AUDIO'}],
    })
    project=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
        title='No ripple',document=document))
    with pytest.raises(ValueError,match='collision'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'move_clip','clip_id':'two','start_frame':20}))
    with pytest.raises(ValueError,match='compatible'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'move_clip','clip_id':'one','start_frame':0,'target_track_id':'a1'}))
    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==document.model_dump(mode='json')


def test_video_project_delete_clip_preserves_all_other_positions_and_ids(setup):
    db,_,ctx=setup
    video=video_asset(db)
    audio=video_asset(db,media_type='audio',content_hash='delete-audio')
    document={
        'tracks':[
            {'id':'v1','type':'VIDEO','clips':[
                {'id':'before','asset_id':video.id,'start_frame':0,'duration_frames':10,'source_in_us':0,'source_out_us':333333},
                {'id':'remove-me','asset_id':video.id,'start_frame':10,'duration_frames':10,'source_in_us':0,'source_out_us':333333},
                {'id':'after','asset_id':video.id,'start_frame':20,'duration_frames':10,'source_in_us':0,'source_out_us':333333}]},
            {'id':'a1','type':'AUDIO','clips':[
                {'id':'audio-later','asset_id':audio.id,'start_frame':30,'duration_frames':10,'source_in_us':0,'source_out_us':333333}]},
            {'id':'captions','type':'CAPTION','captions':[
                {'id':'caption-before','start_frame':0,'end_frame':10,'text':'Before'},
                {'id':'caption-later','start_frame':20,'end_frame':30,'text':'Later'}]},
        ]}
    project=create_video_project(db,ctx,'delete-no-ripple',document)

    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=1,operation={'op':'delete_clip','clip_id':'remove-me'}))

    result=video_projects.TimelineDocument.model_validate_json(project.document_json)
    assert project.revision==2
    assert [(clip.id,clip.start_frame) for clip in result.tracks[0].clips]==[('before',0),('after',20)]
    assert [(clip.id,clip.start_frame) for clip in result.tracks[1].clips]==[('audio-later',30)]
    assert [(caption.id,caption.start_frame,caption.end_frame) for caption in result.tracks[2].captions]==[
        ('caption-before',0,10),('caption-later',20,30)]
    assert 'remove-me' not in {clip.id for track in result.tracks for clip in track.clips}
    assert {clip.id for track in result.tracks for clip in track.clips}=={'before','after','audio-later'}


def test_video_project_ripple_delete_shifts_every_track_and_caption_by_integer_frames(setup):
    db,_,ctx=setup
    video=video_asset(db)
    audio=video_asset(db,media_type='audio',content_hash='ripple-audio')
    document={
        'canvas':{'width':1080,'height':1920,'fps_num':30000,'fps_den':1001},
        'tracks':[
            {'id':'v1','type':'VIDEO','clips':[
                {'id':'before','asset_id':video.id,'start_frame':0,'duration_frames':30,'source_in_us':0,'source_out_us':1001000},
                {'id':'remove-me','asset_id':video.id,'start_frame':30,'duration_frames':30,'source_in_us':0,'source_out_us':1001000},
                {'id':'at-boundary','asset_id':video.id,'start_frame':60,'duration_frames':30,'source_in_us':0,'source_out_us':1001000}]},
            {'id':'v2','type':'VIDEO','clips':[
                {'id':'later-video-track','asset_id':video.id,'start_frame':90,'duration_frames':30,'source_in_us':0,'source_out_us':1001000}]},
            {'id':'a1','type':'AUDIO','clips':[
                {'id':'later-audio','asset_id':audio.id,'start_frame':60,'duration_frames':30,'source_in_us':0,'source_out_us':1001000}]},
            {'id':'captions','type':'CAPTION','captions':[
                {'id':'caption-before','start_frame':0,'end_frame':30,'text':'Before'},
                {'id':'caption-at-boundary','start_frame':60,'end_frame':90,'text':'Boundary'},
                {'id':'caption-later','start_frame':90,'end_frame':120,'text':'Later'}]},
        ]}
    project=create_video_project(db,ctx,'global-ripple-ntsc',document)

    project=video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
        revision=1,operation={'op':'ripple_delete','clip_id':'remove-me'}))

    result=video_projects.TimelineDocument.model_validate_json(project.document_json)
    assert project.revision==2
    assert result.canvas.fps_num==30000 and result.canvas.fps_den==1001
    assert [(clip.id,clip.start_frame,clip.duration_frames) for clip in result.tracks[0].clips]==[
        ('before',0,30),('at-boundary',30,30)]
    assert [(clip.id,clip.start_frame) for clip in result.tracks[1].clips]==[('later-video-track',60)]
    assert [(clip.id,clip.start_frame) for clip in result.tracks[2].clips]==[('later-audio',30)]
    assert [(caption.id,caption.start_frame,caption.end_frame) for caption in result.tracks[3].captions]==[
        ('caption-before',0,30),('caption-at-boundary',30,60),('caption-later',60,90)]
    assert 'remove-me' not in {clip.id for track in result.tracks for clip in track.clips}


@pytest.mark.parametrize('overlap_kind',['video_clip','contained_video_clip','audio_clip','caption'])
def test_video_project_ripple_delete_rejects_intersections_atomically(setup,overlap_kind):
    db,_,ctx=setup
    video=video_asset(db)
    audio=video_asset(db,media_type='audio',content_hash=f'ripple-overlap-{overlap_kind}')
    tracks=[
        {'id':'v1','type':'VIDEO','clips':[
            {'id':'remove-me','asset_id':video.id,'start_frame':30,'duration_frames':30,'source_in_us':0,'source_out_us':1000000}]},
        {'id':'v2','type':'VIDEO','clips':[]},
        {'id':'a1','type':'AUDIO','clips':[]},
        {'id':'captions','type':'CAPTION','captions':[]},
    ]
    if overlap_kind=='video_clip':
        tracks[1]['clips'].append({'id':'overlap','asset_id':video.id,'start_frame':45,'duration_frames':30,
            'source_in_us':0,'source_out_us':1000000})
    elif overlap_kind=='contained_video_clip':
        tracks[1]['clips'].append({'id':'overlap','asset_id':video.id,'start_frame':35,'duration_frames':10,
            'source_in_us':0,'source_out_us':333333})
    elif overlap_kind=='audio_clip':
        tracks[2]['clips'].append({'id':'overlap','asset_id':audio.id,'start_frame':20,'duration_frames':30,
            'source_in_us':0,'source_out_us':1000000})
    else:
        tracks[3]['captions'].append({'id':'overlap-caption','start_frame':59,'end_frame':70,'text':'Overlap'})
    document=video_projects.TimelineDocument.model_validate({'tracks':tracks})
    item=ContentItem(workspace_id='w',profile_id='p',item_key=f'ripple-collision-{overlap_kind}',title='Timeline')
    db.add(item);db.commit()
    project=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',
        content_item_id=item.id,title='Collision case',document=document))
    original=json.loads(project.document_json)

    with pytest.raises(ValueError,match='ripple_delete overlaps'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'ripple_delete','clip_id':'remove-me'}))

    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==original


@pytest.mark.parametrize('operation',['delete_clip','ripple_delete'])
def test_video_project_delete_operations_reject_unknown_clip_without_persisting(setup,operation):
    db,_,ctx=setup
    asset=video_asset(db)
    document=video_document(asset.id)
    project=create_video_project(db,ctx,f'{operation}-unknown-id',document)
    original=json.loads(project.document_json)

    with pytest.raises(ValueError,match='exactly one clip'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':operation,'clip_id':'missing'}))

    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==original


def test_video_project_delete_operation_enforces_mutating_workspace_role(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    project=create_video_project(db,ctx,'delete-role-check',video_document(asset.id))
    viewer=TenantContext(user_id=ctx.user_id,workspace_id=ctx.workspace_id,role='viewer')

    with pytest.raises(TenantAccessDenied,match='role cannot perform'):
        video_projects.execute_operation(db,viewer,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'delete_clip','clip_id':'clip-1'}))

    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==video_projects.TimelineDocument.model_validate(
        video_document(asset.id)).model_dump(mode='json')


def test_video_project_split_rejects_track_id_collision_without_revision_change(setup):
    db,_,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-ops-track-id',title='Video item')
    db.add(item);db.commit()
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
        title='Track ID collision',document=document))
    with pytest.raises(ValueError,match='unique'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'split_clip','clip_id':'clip-1','split_frame':15,'new_clip_id':'audio'}))
    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==document.model_dump(mode='json')


def test_video_project_revalidates_full_document_before_revision_cas(setup,monkeypatch):
    from pydantic import ValidationError
    db,_,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-ops-invalid-result',title='Video item')
    db.add(item);db.commit()
    document=video_projects.TimelineDocument.model_validate(video_document(asset.id))
    project=video_projects.create(db,ctx,video_projects.ProjectCreate(profile_id='p',content_item_id=item.id,
        title='Invalid operation result',document=document))
    apply=video_projects._apply_operation
    def apply_invalid_document(candidate,operation):
        apply(candidate,operation)
        clip=candidate.tracks[0].clips[0]
        candidate.tracks[0].clips[0]=clip.model_copy(update={'duration_frames':0})
    monkeypatch.setattr(video_projects,'_apply_operation',apply_invalid_document)
    with pytest.raises(ValidationError,match='greater than 0'):
        video_projects.execute_operation(db,ctx,project.id,video_projects.ProjectOperationRequest(
            revision=1,operation={'op':'split_clip','clip_id':'clip-1','split_frame':15,'new_clip_id':'clip-2'}))
    db.expire_all()
    unchanged=db.get(VideoProject,project.id)
    assert unchanged.revision==1
    assert json.loads(unchanged.document_json)==document.model_dump(mode='json')


def test_video_project_api_creation_read_update_and_tenant_isolation(setup,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    db,factory,ctx=setup
    asset=video_asset(db)
    item=ContentItem(workspace_id='w',profile_id='p',item_key='video-api',title='Video item')
    db.add_all([item,Workspace(id='w',name='W',slug='w'),Workspace(id='other',name='Other',slug='other'),
        User(id='u',email='u@example.invalid',display_name='U'),User(id='v',email='v@example.invalid',display_name='V')])
    db.flush()
    db.add_all([WorkspaceMember(user_id='u',workspace_id='w',role='owner'),
        WorkspaceMember(user_id='v',workspace_id='other',role='owner')])
    foreign_item=ContentItem(workspace_id='other',profile_id='other',item_key='foreign-api',title='Foreign')
    db.add(foreign_item);db.commit()
    foreign_project=video_projects.create(db,TenantContext(user_id='v',workspace_id='other',role='owner'),
        video_projects.ProjectCreate(profile_id='other',content_item_id=foreign_item.id,title='Private project'))
    foreign_project_id=foreign_project.id
    monkeypatch.setattr(main,'SessionLocal',factory)
    monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false')
    monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            payload={'profile_id':'p','content_item_id':item.id,'title':'API project','document':video_document(asset.id)}
            created=client.post('/api/video/projects',json=payload)
            assert created.status_code==200,created.text
            project=created.json();project_id=project['id']
            assert project['revision']==1
            expected=video_projects.TimelineDocument.model_validate(payload['document']).model_dump(mode='json')
            assert client.get(f'/api/video/projects/{project_id}').json()['document']==expected
            updated=client.put(f'/api/video/projects/{project_id}',json={
                'revision':1,'title':'Saved API project','document':payload['document']})
            assert updated.status_code==200 and updated.json()['revision']==2
            stale=client.put(f'/api/video/projects/{project_id}',json={
                'revision':1,'title':'Stale','document':payload['document']})
            assert stale.status_code==409
            assert client.get('/api/video/projects/99999').status_code==404
            assert client.get(f'/api/video/projects/{foreign_project_id}').status_code==404
            denied_update=client.put(f'/api/video/projects/{foreign_project_id}',json={
                'revision':1,'title':'Unauthorized','document':video_document()})
            assert denied_update.status_code==404
            operated=client.post(f'/api/video/projects/{project_id}/operations',json={
                'revision':2,'operation':{'op':'split_clip','clip_id':'clip-1','split_frame':15,'new_clip_id':'clip-2'}})
            assert operated.status_code==200 and operated.json()['revision']==3
            history=client.get(f'/api/video/projects/{project_id}/history')
            assert history.status_code==200 and history.json()['can_undo'] is True
            assert history.json()['can_redo'] is False
            undone=client.post(f'/api/video/projects/{project_id}/undo',json={'revision':3})
            assert undone.status_code==200 and undone.json()['revision']==4
            redone=client.post(f'/api/video/projects/{project_id}/redo',json={'revision':4})
            assert redone.status_code==200 and redone.json()['revision']==5
            stale_undo=client.post(f'/api/video/projects/{project_id}/undo',json={'revision':3})
            assert stale_undo.status_code==409
            stale_operation=client.post(f'/api/video/projects/{project_id}/operations',json={
                'revision':2,'operation':{'op':'delete_clip','clip_id':'clip-1'}})
            assert stale_operation.status_code==409
            stale_missing_clip=client.post(f'/api/video/projects/{project_id}/operations',json={
                'revision':2,'operation':{'op':'delete_clip','clip_id':'does-not-exist'}})
            assert stale_missing_clip.status_code==409
            missing_clip=client.post(f'/api/video/projects/{project_id}/operations',json={
                'revision':5,'operation':{'op':'delete_clip','clip_id':'does-not-exist'}})
            assert missing_clip.status_code==422
            invalid_operation=client.post(f'/api/video/projects/{project_id}/operations',json={
                'revision':5,'operation':{'op':'trim_clip','clip_id':'clip-1','start_frame':0,'end_frame':0}})
            assert invalid_operation.status_code==422
            assert client.get(f'/api/video/projects/{project_id}').json()['revision']==5
            denied_operation=client.post(f'/api/video/projects/{foreign_project_id}/operations',json={
                'revision':1,'operation':{'op':'split_clip','clip_id':'clip-1','split_frame':10,'new_clip_id':'split'}})
            assert denied_operation.status_code==404
            foreign=client.post('/api/video/projects',json={**payload,'profile_id':'other',
                'content_item_id':foreign_item.id})
            assert foreign.status_code==404
            invalid=client.post('/api/video/projects',json={**payload,
                'document':{**payload['document'],'schema_version':2}})
            assert invalid.status_code==422
    finally:
        main.app.dependency_overrides.clear()


def test_restart_between_handoff_qa_and_artifact_receipt_reuses_durable_work(setup,monkeypatch):
    db,factory,ctx=setup
    _,row=final_artifact(db,ctx)
    production.handoff(db,ctx,row,production.ReviewHandoff(platform='instagram'))
    aid,sid=row.id,row.slot_id;db.close();db=factory()
    content_runs.recover(db)
    row=production.get(db,ctx,aid)
    assert production.handoff(db,ctx,row,production.ReviewHandoff()).slot_id==sid
    # QA/Copy/Review commit successfully, then process exits before artifact receipt sync.
    with monkeypatch.context() as patch:
        patch.setattr(production,'sync_review',lambda *a:None)
        drain(db)
    options=db.scalars(select(ReviewOption.id)).all()
    assert options and row.status=='QA_PENDING'
    db.close();db=factory()
    content_runs.recover(db);drain(db)
    row=production.get(db,ctx,aid)
    assert row.status=='REVIEW' and row.slot_id==sid
    assert db.scalars(select(ReviewOption.id)).all()==options
    assert len(db.scalars(select(EditorialSlot)).all())==1
    assert len(db.scalars(select(SlotAsset)).all())==1
    assert db.scalar(select(Post)) is None
    from app.services import meta_api
    meta_api._request.assert_not_called()
    db.close()


def test_derivation_does_not_inflate_content_run_completed_outputs(setup,monkeypatch):
    db,_,ctx=setup;model(monkeypatch)
    run=content_runs.create(db,ctx,generated_request());drain(db)
    initial=content_runs.describe(db,run)['production_artifact_ids']
    production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key='derived',artifact_type='SHOT_LIST',title='Production follow-up',parent_id=initial[0]))
    result=content_runs.describe(db,run)
    assert result['artifact_count']==5 and result['production_artifact_ids']==initial
    assert production.generate_run(db,run)=={'artifacts':5,'reused':True}


def test_revision_conflicts_and_malformed_shots_are_rejected(setup):
    db,_,ctx=setup
    row=make(db,ctx)
    edited=production.ArtifactEdit(revision=row.revision,title='Edited recipe',payload={'text':'Record the revised recipe.'})
    production.edit(db,ctx,row,edited)
    count=len(db.scalars(select(ArtifactEvent)).all())
    production.edit(db,ctx,row,edited)
    assert len(db.scalars(select(ArtifactEvent)).all())==count
    with pytest.raises(ValueError):production.edit(db,ctx,row,edited.model_copy(update={'title':'Stale edit'}))
    with pytest.raises(ValueError):production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key='bad-shots',artifact_type='VIDEO_BRIEF',title='Invalid shots',payload={'shots':'prose'}))
    assert production.get(db,ctx,row.id).title=='Edited recipe'


def test_review_approval_after_final_qa_materializes_one_post_with_policy_off(setup):
    from app.models import ProfilePolicy
    from app.services import meta_api
    db,_,ctx=setup
    db.get(ProfilePolicy,'p').publishing_enabled=False;db.commit()
    _,row=final_artifact(db,ctx)
    production.handoff(db,ctx,row,production.ReviewHandoff(platform='instagram'));drain(db)
    assert db.scalar(select(Post)) is None
    option=db.scalar(select(ReviewOption).where(ReviewOption.slot_id==row.slot_id))
    accepted=review_service.approve_option(db,option.id)
    assert review_service.approve_option(db,option.id)['post_id']==accepted['post_id']
    assert production.serialize(db,row)['post_id']==accepted['post_id']
    production.handoff(db,ctx,row,production.ReviewHandoff());drain(db)
    assert len(db.scalars(select(Post)).all())==1
    meta_api._request.assert_not_called()


def test_production_strategy_context_compacts_large_theme_inventory():
    themes=[
        {
            'theme':f'theme-{i}',
            'priority_score':i,
            'trend_status':'ACTIVE',
            'trend_direction':'UP',
            'performance_score':0.5,
            'market_score':0.4,
            'business_score':0.3,
            'paid_score':0.2,
            'sources':['source']*20,
            'events':[{'title':'event','details':'x'*500}],
            'signal_ids':list(range(50)),
        }
        for i in range(41)
    ]
    plan={
        'strategy':{
            'profile_id':'p',
            'horizon_days':30,
            'frequency':{'weekly':3},
            'allocation':{'p':5},
            'formats':{'reel':0.6,'photo':0.4},
            'timing':{'preferred_hours':[18,19,20]},
            'policy':{'mode':'balanced'},
            'themes':themes,
        }
    }

    compact=production._production_strategy_context(plan)

    assert len(compact['themes'])==8
    assert compact['themes'][0]['theme']=='theme-0'
    assert compact['themes'][7]['theme']=='theme-7'
    assert 'sources' not in compact['themes'][0]
    assert 'events' not in compact['themes'][0]
    assert 'signal_ids' not in compact['themes'][0]
    assert compact['frequency']=={'weekly':3}
    assert compact['formats']=={'reel':0.6,'photo':0.4}


def test_artifact_response_format_enforces_requested_items():
    schema = production._artifact_response_format([1, 2], require_shots=True)

    assert schema["type"] == "json_schema"
    definition = schema["json_schema"]["schema"]
    items = definition["properties"]["items"]

    assert items["minItems"] == 2
    assert items["maxItems"] == 2

    artifact = items["items"]
    assert artifact["properties"]["index"]["enum"] == [1, 2]

    shots = artifact["properties"]["payload"]["properties"]["shots"]
    assert shots["minItems"] == 1


def test_artifact_chat_retries_without_response_format_when_unsupported(monkeypatch):
    unsupported = Mock(status_code=400)
    unsupported.json.return_value = {
        "error": {
            "param": "response_format",
            "message": "response_format json_schema is not supported",
        }
    }
    success = Mock(status_code=200)

    post = Mock(side_effect=[unsupported, success])
    monkeypatch.setattr(production.httpx, "post", post)

    payload = {
        "model": "test",
        "messages": [],
        "response_format": {"type": "json_schema"},
    }

    result = production._post_artifact_chat(
        "http://example.test/chat/completions",
        json=payload,
        timeout=10,
    )

    assert result is success
    assert post.call_count == 2
    assert "response_format" in post.call_args_list[0].kwargs["json"]
    assert "response_format" not in post.call_args_list[1].kwargs["json"]
    assert "response_format" in payload


def test_artifact_chat_does_not_retry_unrelated_400(monkeypatch):
    failure = Mock(status_code=400)
    failure.json.return_value = {
        "error": {
            "param": "model",
            "message": "unknown model",
        }
    }

    post = Mock(return_value=failure)
    monkeypatch.setattr(production.httpx, "post", post)

    result = production._post_artifact_chat(
        "http://example.test/chat/completions",
        json={
            "model": "missing",
            "messages": [],
            "response_format": {"type": "json_schema"},
        },
        timeout=10,
    )

    assert result is failure
    assert post.call_count == 1
