import json
from datetime import date,datetime,timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import select,text
from sqlalchemy.orm import sessionmaker

from app.models import (Asset,BrandKit,ContentSession,EditorialSlot,PipelineJob,Post,PostAsset,Profile,ProfilePolicy,
                        ProfileRelationship,ProviderConnection,ReviewOption,SlotAsset,User,Workspace,WorkspaceMember,ProductionArtifact,PostDistribution)
from app.services import (content_runs,creative_planner,job_queue,job_runner,multi_profile as multi,profile_relationships as relationships,
                          quality_orchestrator,review_service,session_planner,production_artifacts,db_migrations)
from app.services.tenancy import TenantContext,TenantAccessDenied
from test_content_runs import setup


@pytest.fixture
def env(setup,monkeypatch):
    db,factory,ctx=setup
    db.add_all([User(id='u',email='u@example.invalid',display_name='Operator'),Workspace(id='w',name='Agency',slug='agency'),Workspace(id='other',name='Foreign',slug='foreign')]);db.flush()
    db.add(WorkspaceMember(user_id='u',workspace_id='w',role='owner'))
    p=db.get(Profile,'p');p.name='Metro House';p.description='apartments investors B2B';p.tone_prompt='Investor facts'
    for pid,name,description,tone in [('b','Panorama','apartments families B2C','Warm family tone'),('c','Aurivon','apartments premium B2C','Quiet precision')]:
        db.add(Profile(id=pid,workspace_id='w',name=name,description=description,tone_prompt=tone))
        db.add(ProfilePolicy(profile_id=pid,generation_mode='existing_media',allowed_formats_json='["photo"]',publishing_enabled=False,daily_post_cap=3))
    db.flush()
    originals=db.scalars(select(Asset).where(Asset.profile_id=='p')).all()
    for asset in originals:
        asset.tags=json.dumps({'vision':{'subject':'apartments building facade','tags':['apartments'],'issues':[]}})
        for pid in ('b','c'):db.add(Asset(profile_id=pid,path=asset.path,filename=asset.filename,content_hash=asset.content_hash,ai_score=90,tags=asset.tags))
    for pid in ('p','b','c'):
        db.add(BrandKit(profile_id=pid,category='property',brand_voice={'p':'Investment facts','b':'Family homes','c':'Premium design'}[pid],tagline='Only '+pid))
    db.get(ProfilePolicy,'p').publishing_enabled=False
    db.commit()
    strategy_calls=[]
    def strategy(db,pid,horizon):
        strategy_calls.append(pid)
        return dict(frequency={'target_posts':6},allocation={'experiment':6},themes=[{'theme':'apartments','priority_score':1}],formats={})
    monkeypatch.setattr(job_runner.strategy_engine,'build_strategy',strategy)
    monkeypatch.setattr(session_planner,'build_strategy',strategy)
    requests=[];fail_copy={'profile':None,'remaining':0}
    def llm(url,**kwargs):
        value=json.loads(kwargs['json']['messages'][-1]['content']);requests.append(value)
        if 'indices' in value:
            data={'items':[{'index':i,'title':'apartments '+str(i),'payload':{'text':'Record the apartment tour with a clear entrance, living area and balcony.'}} for i in value['indices']]}
        elif 'slots' in value:
            data={'slots':[{'slot_id':s['slot_id'],'media_query':'apartments facade','visual_concept':'Apartment building'} for s in value['slots']]}
        else:
            pid=value['profile']['id']
            if pid==fail_copy['profile'] and fail_copy['remaining']:
                fail_copy['remaining']-=1;raise ValueError('temporary copy outage for '+pid)
            data={'items':[{'option_id':o['option_id'],'caption':pid+' '+value['target_brand']['brand_voice']} for o in value['options']]}
        response=Mock();response.json.return_value={'choices':[{'message':{'content':json.dumps(data)}}]};return response
    monkeypatch.setattr(creative_planner.httpx,'post',llm)
    return db,factory,ctx,requests,strategy_calls,fail_copy


def req(**kwargs):
    values=dict(target_profile_ids=['p','b','c'],brief='Prepare apartments content',target_count=6,horizon_days=7,start_date=date(2030,11,11),request_key='coordinated')
    values.update(kwargs);return content_runs.RunRequest(**values)


def relate(env,target='b',**kwargs):
    db,_,ctx,*_=env
    values=dict(source_profile_id='p',target_profile_id=target,enabled=True,calendar_context_enabled=True,overlap='PARTIAL',reuse_modes=['SAME_ASSET_VARIANT_COPY'])
    values.update(kwargs);return relationships.create(db,ctx,relationships.Create(**values))


def work(db):
    for _ in range(500):
        job=job_queue.claim_next(db,operator_only=True)
        if not job:return
        try:job_runner.run_job(db,job)
        except Exception:pass
        job_queue.refresh_session_status(db,db.get(ContentSession,job.session_id))
    pytest.fail('unbounded work')


def scheduled(db,pid,hour=18):
    row=Post(profile_id=pid,title='Existing apartments',category='apartments',caption='Approved existing',status='SCHEDULED',publish_at=datetime(2030,11,11,hour,10),review_state='APPROVED')
    db.add(row);db.commit();return row


def test_three_profile_acceptance_calendar_reuse_target_copy_and_review(env):
    db,factory,ctx,payloads,strategies,_=env
    for pid in ('p','b','c'):db.get(ProfilePolicy,pid).publishing_enabled=True
    db.commit() # Production completion still cannot publish, even with profile publishing enabled.
    ab=relate(env);ac=relate(env,'c',blocked_topics=['luxury'])
    b=scheduled(db,'b');c=scheduled(db,'c')
    bad=db.scalar(select(Asset).where(Asset.profile_id=='p'));bad.tags=json.dumps({'vision':{'subject':'luxury yachts','tags':['luxury'],'issues':[]}});db.commit()
    before=(b.publish_at,c.publish_at,b.caption,c.caption)
    run=content_runs.create(db,ctx,req());root_id=run.id
    data=content_runs.describe(db,run)
    assert data['requested_count']==6 and sum(data['allocation'].values())==6
    assert data['allocation']=={'b':2,'c':2,'p':2}
    assert len(multi.children(db,run))==3 and db.scalar(select(PipelineJob).where(PipelineJob.session_id==root_id)) is None
    assert {e['calendar']['profile_id'] for e in data['coordination']['profiles']['p']['calendar_context']}=={'b','c'}
    opportunities=data['reuse_opportunities'];assert opportunities
    assert all(o['source_profile_id']=='p' and o['target_profile_id'] in {'b','c'} for o in opportunities)
    assert not any(o['source']['id']==bad.id for o in opportunities)
    assert all(not o['supported_now'] and o['message_adaptation_required'] for o in opportunities)
    assert all(w['avoided_new_production']==0 for w in data['coordination']['workload'].values())
    work(db)
    result=content_runs.describe(db,run)
    assert result['review_ready']==6 and result['planned_count']==6 and result['automation_complete'],result
    assert {p['profile_id']:p['progress']['review_ready'] for p in result['per_profile']}=={'b':2,'c':2,'p':2}
    assert result['calendar_warnings'] and any(w['code']=='COORDINATION_ADJUSTED' for w in result['calendar_warnings'])
    assert (b.publish_at,c.publish_at,b.caption,c.caption)==before
    assert sorted(strategies)==['b','c','p']
    copies=[p for p in payloads if 'options' in p]
    assert {p['profile']['id'] for p in copies}=={'p','b','c'}
    for payload in copies:
        pid=payload['profile']['id'];assert payload['target_brand']['profile_id']==pid
        assert payload['target_brand']['tagline']=='Only '+pid
        assert all(db.get(Asset,a['id']).profile_id==pid for option in payload['options'] for a in option['assets'])
    assert db.scalars(select(Post)).all()==[b,c]
    assert len(db.scalars(select(Asset)).all())==60
    db.close();db=factory();content_runs.recover(db)
    assert content_runs.create(db,ctx,req(target_profile_ids=['c','p','b','p'])).id==root_id
    assert content_runs.describe(db,db.get(ContentSession,root_id))['review_ready']==6
    assert len(db.scalars(select(ReviewOption)).all())<=18
    db.close()


def test_normalization_total_count_allocation_and_replay_conflict(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(target_profile_ids=['p','b','p','c']))
    assert json.loads(run.context_json)['target_profile_ids']==['b','c','p']
    assert content_runs.create(db,ctx,req(target_profile_ids=['c','p','b'])).id==run.id
    assert sum(json.loads(run.context_json)['_coordination']['allocation'].values())==6
    for values in ({'target_profile_ids':['p','b']},{'target_count':7},{'brief':'changed'},{'horizon_days':8}):
        with pytest.raises(ValueError,match='different request'):content_runs.create(db,ctx,req(**values))
    with pytest.raises(ValueError,match='different request'):content_runs.create(db,ctx,req(target_profile_ids=['p']))


@pytest.mark.parametrize('targets',[['p','other'],['p','missing']])
def test_foreign_or_missing_target_rejected_without_partial_work(env,targets):
    db,_,ctx,*_=env
    with pytest.raises(TenantAccessDenied):content_runs.create(db,ctx,req(target_profile_ids=targets))
    assert db.scalar(select(ContentSession)) is None


def test_inactive_target_and_viewer_mutation_rejected(env):
    db,_,ctx,*_=env;db.get(Profile,'b').active=False;db.commit()
    with pytest.raises(ValueError,match='Inactive'):content_runs.create(db,ctx,req())
    with pytest.raises(TenantAccessDenied):content_runs.create(db,TenantContext('u','w','viewer'),req())


@pytest.mark.parametrize('source,target',[('p','p'),('p','other'),('other','p')])
def test_invalid_relationships_are_rejected(env,source,target):
    with pytest.raises((ValueError,TenantAccessDenied)):relate(env,target,source_profile_id=source)


def test_relationship_defaults_modes_roles_revision_and_audit(env):
    db,_,ctx,*_=env
    row=relationships.create(db,ctx,relationships.Create(source_profile_id='p',target_profile_id='b'))
    assert not row.enabled and not row.calendar_context_enabled and row.overlap=='NONE'
    assert relationships.create(db,ctx,relationships.Create(source_profile_id='p',target_profile_id='b')).id==row.id
    with pytest.raises(ValueError):relationships.Create(source_profile_id='p',target_profile_id='b',reuse_modes=['UNKNOWN'])
    with pytest.raises(TenantAccessDenied):relationships.edit(db,TenantContext('u','other','owner'),row,relationships.Edit(revision=1))
    with pytest.raises(TenantAccessDenied):relationships.edit(db,TenantContext('u','w','viewer'),row,relationships.Edit(revision=1))
    relationships.edit(db,ctx,row,relationships.Edit(revision=1,enabled=True,overlap='PARTIAL',reuse_modes=['SAME_ASSET_VARIANT_COPY']))
    assert row.revision==2 and len(relationships.detail(db,ctx,row)['history'])==2
    with pytest.raises(ValueError,match='Stale'):relationships.edit(db,ctx,row,relationships.Edit(revision=1))


def test_no_relationship_no_calendar_or_reuse_context(env):
    db,_,ctx,*_=env;scheduled(db,'b')
    run=content_runs.create(db,ctx,req(target_profile_ids=['p']))
    result=content_runs.describe(db,run)
    assert not result['coordination']['calendar_context'] and not result['reuse_opportunities']


def test_disabling_edge_blocks_future_reuse_but_retains_historical_evidence(env):
    db,_,ctx,*_=env;edge=relate(env)
    old=content_runs.create(db,ctx,req());old_context=old.context_json
    assert content_runs.describe(db,old)['reuse_opportunities']
    relationships.edit(db,ctx,edge,relationships.Edit(revision=edge.revision,enabled=False))
    assert old.context_json==old_context
    assert all(not o['eligible_now'] for o in content_runs.describe(db,old)['reuse_opportunities'])
    fresh=content_runs.create(db,ctx,req(request_key='disabled'))
    assert not content_runs.describe(db,fresh)['reuse_opportunities']


@pytest.mark.parametrize('mode',['SAME_ASSET_SAME_MESSAGE','SAME_ASSET_VARIANT_COPY','DERIVATIVE_EDIT','NATIVE_COLLAB'])
def test_reuse_modes_are_permissioned_and_native_is_not_executable(env,mode):
    db,_,ctx,*_=env
    relate(env,reuse_modes=[mode],native_collaboration=True,overlap='STRONG')
    run=content_runs.create(db,ctx,req())
    opportunities=content_runs.describe(db,run)['reuse_opportunities']
    if mode=='SAME_ASSET_SAME_MESSAGE':assert not opportunities # different audiences/brand voice
    else:
        assert opportunities and {o['mode'] for o in opportunities}=={mode}
        assert all(o['status']=='PLANNING_ONLY' and not o['supported_now'] for o in opportunities)
        if mode=='NATIVE_COLLAB':assert all(o['blocker']=='CAPABILITY_NOT_IMPLEMENTED' for o in opportunities)


def test_topic_permissions_exclude_incompatible_sources(env):
    db,_,ctx,*_=env
    relate(env,allowed_topics=['food'],blocked_topics=['apartments'])
    run=content_runs.create(db,ctx,req())
    assert not content_runs.describe(db,run)['reuse_opportunities']


def test_single_target_can_inspect_permitted_sibling_calendars_without_mutating_them(env):
    db,_,ctx,*_=env;relate(env);relate(env,'c')
    b=scheduled(db,'b');c=scheduled(db,'c');original=(b.publish_at,c.publish_at)
    run=content_runs.create(db,ctx,req(target_profile_ids=['p'],target_count=2));work(db)
    result=content_runs.describe(db,run)
    assert result['review_ready']==2 and result['calendar_warnings']
    assert (b.publish_at,c.publish_at)==original
    slots=db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==run.id)).all()
    assert all(slot.scheduled_for!=b.publish_at for slot in slots)
    assert {p.id for p in db.scalars(select(Profile)).all()}=={'p','b','c','other'}


def test_calendar_permission_direction_is_not_implicitly_symmetric(env):
    db,_,ctx,*_=env;relate(env);scheduled(db,'p')
    run=content_runs.create(db,ctx,req(target_profile_ids=['b']))
    assert not content_runs.describe(db,run)['coordination']['calendar_context']


def test_capacity_overload_is_explicit_and_never_multiplies_requested_count(env):
    db,_,ctx,*_=env
    for pid in ('p','b','c'):
        db.get(ProfilePolicy,pid).daily_post_cap=1
        scheduled(db,pid)
    request=req(target_count=6,horizon_days=1)
    run=content_runs.create(db,ctx,request)
    result=content_runs.describe(db,run)
    assert result['requested_count']==6 and result['allocation']=={'b':0,'c':0,'p':0}
    assert result['gap_count']==6 and not result['coordination']['calendar_feasible']
    assert not multi.children(db,run) and run.status=='COMPLETED_WITH_GAPS'
    assert len(db.scalars(select(Post)).all())==3


def test_recoverable_profile_copy_failure_does_not_stall_other_profiles(env):
    db,_,ctx,_,_,fail=env;fail.update(profile='b',remaining=1)
    run=content_runs.create(db,ctx,req());work(db)
    result=content_runs.describe(db,run)
    progress={p['profile_id']:p['progress'] for p in result['per_profile']}
    assert progress['c']['review_ready']==2 and progress['p']['review_ready']==2
    assert progress['b']['review_ready']<2 and result['review_ready']>=4
    ready=set(result['review_ids'])
    for job in db.scalars(select(PipelineJob).where(PipelineJob.profile_id=='b',PipelineJob.status=='PENDING')).all():job.not_before=None
    db.commit();work(db)
    final=content_runs.describe(db,run)
    assert final['review_ready']==6 and ready.issubset(final['review_ids'])


def test_pause_resume_cancel_parent_controls_and_restart_preserve_work(env):
    db,factory,ctx,*_=env
    run=content_runs.create(db,ctx,req());rid=run.id
    content_runs.control(db,run,'pause');assert job_queue.claim_next(db,operator_only=True) is None
    assert all(child.status=='PAUSED' for child in multi.children(db,run))
    db.close();db=factory();content_runs.recover(db);run=db.get(ContentSession,rid)
    assert job_queue.claim_next(db,operator_only=True) is None
    content_runs.control(db,run,'resume');work(db)
    before=content_runs.describe(db,run);counts=[len(db.scalars(select(model)).all()) for model in (PipelineJob,EditorialSlot,ReviewOption,Asset)]
    db.close();db=factory();content_runs.recover(db);run=db.get(ContentSession,rid);work(db)
    assert before['review_ids']==content_runs.describe(db,run)['review_ids']
    assert counts==[len(db.scalars(select(model)).all()) for model in (PipelineJob,EditorialSlot,ReviewOption,Asset)]
    content_runs.control(db,run,'cancel')
    assert job_queue.claim_next(db,operator_only=True) is None
    with pytest.raises(ValueError,match='Cancelled'):content_runs.control(db,run,'resume')
    assert db.scalar(select(Post)) is None
    db.close()


def test_running_stage_prevents_partial_group_control(env):
    db,_,ctx,*_=env;run=content_runs.create(db,ctx,req())
    job=job_queue.claim_next(db,operator_only=True)
    with pytest.raises(ValueError,match='running'):content_runs.control(db,run,'pause')
    assert all(child.status!='PAUSED' for child in multi.children(db,run))
    job_runner.run_job(db,job)


def test_rejection_is_profile_local_and_no_post_exists_before_approval(env):
    db,_,ctx,*_=env;run=content_runs.create(db,ctx,req());work(db)
    assert db.scalar(select(Post)) is None
    a=review_service.feed(db,'p')['items'][0];b=review_service.feed(db,'b')['items'][0]
    option_a=db.get(ReviewOption,a['options'][0]['id']);option_b=db.get(ReviewOption,b['options'][0]['id'])
    review_service.reject_option(db,option_a.id)
    assert option_a.status=='REJECTED' and option_b.status=='READY'
    assert db.scalar(select(Post)) is None


def test_asset_ownership_is_never_relaxed_for_reuse(env):
    db,_,ctx,*_=env;relate(env);run=content_runs.create(db,ctx,req());work(db)
    for option in db.scalars(select(ReviewOption)).all():
        assert all(db.get(Asset,aid).profile_id==option.profile_id for aid in json.loads(option.asset_ids_json))
    assert len(db.scalars(select(Asset)).all())==60


def test_no_foreign_provider_or_analytics_context_enters_planner(env):
    db,_,ctx,payloads,*_=env;relate(env)
    db.add(ProviderConnection(workspace_id='w',profile_id='b',provider='fake',external_account_id='private-account',token_reference='private-token',metadata_json='{"secret":"DO_NOT_SHARE"}'))
    db.commit();run=content_runs.create(db,ctx,req());work(db)
    for value in payloads:
        text_value=json.dumps(value)
        assert 'private-account' not in text_value and 'private-token' not in text_value and 'DO_NOT_SHARE' not in text_value
        assert 'analytics' not in value and 'performance' not in value
        if 'options' in value:assert value['target_brand']['profile_id']==value['profile']['id']


def test_multi_profile_artifact_outputs_keep_identity_defaults_and_ownership(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(output_type='SCRIPT',target_count=5));work(db)
    result=content_runs.describe(db,run)
    assert sum(len(p['progress']['production_artifact_ids']) for p in result['per_profile'])==5
    assert db.scalar(select(Post)) is None and db.scalar(select(ReviewOption)) is None
    for child in multi.children(db,run):
        assert json.loads(child.context_json)['_identity_binding']['identity_mode']=='NONE' or not json.loads(child.context_json)['_identity_binding'].get('identity_profile_id')


def test_reuse_recommendation_does_not_materialize_foreign_assets_when_target_has_no_media(env):
    db,_,ctx,*_=env;relate(env)
    db.query(Asset).filter(Asset.profile_id=='b').delete(synchronize_session=False);db.commit()
    run=content_runs.create(db,ctx,req());work(db)
    result=content_runs.describe(db,run)
    b=next(p for p in result['per_profile'] if p['profile_id']=='b')
    assert b['workload']['potential_reuse_outputs']==2 and b['workload']['new_production_required']==2
    assert b['progress']['review_ready']==0 and b['progress']['gap_count']==2
    assert db.scalar(select(Asset).where(Asset.profile_id=='b')) is None
    assert not db.scalars(select(ReviewOption).where(ReviewOption.profile_id=='b')).all()
    assert result['review_ready']==4 and db.scalar(select(Post)) is None


def test_disabled_or_no_mode_relationship_cannot_recommend_reuse(env):
    db,_,ctx,*_=env
    relate(env,enabled=False)
    relate(env,'c',reuse_modes=[])
    run=content_runs.create(db,ctx,req())
    assert not content_runs.describe(db,run)['reuse_opportunities']


def test_same_message_requires_explicit_permission_and_matching_profile_context(env):
    db,_,ctx,*_=env
    b=db.get(Profile,'b');p=db.get(Profile,'p');b.description=p.description;b.tone_prompt=p.tone_prompt
    db.get(BrandKit,'b').brand_voice=db.get(BrandKit,'p').brand_voice
    db.get(BrandKit,'b').tagline=db.get(BrandKit,'p').tagline;db.commit()
    relate(env,overlap='STRONG',reuse_modes=['SAME_ASSET_SAME_MESSAGE'])
    run=content_runs.create(db,ctx,req())
    assert content_runs.describe(db,run)['reuse_opportunities']
    assert all(o['mode']=='SAME_ASSET_SAME_MESSAGE' and not o['message_adaptation_required'] and o['message_review_required'] for o in content_runs.describe(db,run)['reuse_opportunities'])


def test_mid_execution_deactivation_is_scoped_to_one_profile(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req());db.get(Profile,'b').active=False;db.commit();work(db)
    result=content_runs.describe(db,run)
    assert result['review_ready']==4 and result['partially_failed']
    b=next(p for p in result['per_profile'] if p['profile_id']=='b')
    assert b['progress']['status']=='ERROR' and b['progress']['gap_count']==2


def test_relationship_disabled_before_planning_is_not_used_for_future_calendar_choices(env):
    db,_,ctx,*_=env;row=relate(env);scheduled(db,'b')
    run=content_runs.create(db,ctx,req(target_profile_ids=['p'],target_count=1))
    relationships.edit(db,ctx,row,relationships.Edit(revision=row.revision,enabled=False));work(db)
    warnings=content_runs.describe(db,run)['calendar_warnings']
    assert any(w['code']=='RELATIONSHIP_CHANGED' for w in warnings)
    assert not any(w['code']=='COORDINATION_ADJUSTED' for w in warnings)


def test_additive_migration_preserves_legacy_sessions_and_does_not_backfill_keys(env):
    db,factory,ctx,*_=env
    from app.models import ContentSession
    old=ContentSession(profile_id='p',kind='content_run',request_key='legacy',context_json='{}');db.add(old);db.commit();sid=old.id
    engine=db.bind;db.close()
    with engine.begin() as conn:
        conn.execute(text('DROP TABLE profile_relationships'))
        import re
        ddl=conn.execute(text("SELECT sql FROM sqlite_master WHERE type='table' AND name='content_sessions'")).scalar_one()
        ddl='\n'.join(line for line in ddl.splitlines() if 'request_workspace_id' not in line and 'parent_session_id' not in line)
        ddl=re.sub(r',\s*\)$','\n)',ddl).replace('CREATE TABLE content_sessions (','CREATE TABLE content_sessions_v13 (')
        conn.execute(text(ddl))
        columns=','.join(row[1] for row in conn.execute(text('PRAGMA table_info(content_sessions_v13)')))
        conn.execute(text(f'INSERT INTO content_sessions_v13 ({columns}) SELECT {columns} FROM content_sessions'))
        conn.execute(text('DROP TABLE content_sessions'));conn.execute(text('ALTER TABLE content_sessions_v13 RENAME TO content_sessions'))
        conn.execute(text('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,name TEXT,applied_at TEXT)'))
        for version in range(1,14):conn.execute(text("INSERT INTO schema_migrations VALUES (:v,'existing','previous')"),{'v':version})
    assert db_migrations.apply(engine)['applied']==[14,15,16,17,18,19]
    assert db_migrations.apply(engine)['applied']==[]
    with factory() as restored:
        row=restored.get(ContentSession,sid)
        assert row.request_key=='legacy' and row.request_workspace_id is None and row.parent_session_id is None
        assert restored.scalar(select(ProfileRelationship)) is None


def test_api_group_creation_replay_list_control_and_relationship_tenancy(env,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    db,factory,ctx,*_=env
    monkeypatch.setattr(main,'SessionLocal',factory);monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false');monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            relationship=client.post('/api/profile-relationships',json={'source_profile_id':'p','target_profile_id':'b','enabled':True,'calendar_context_enabled':True,'overlap':'PARTIAL','reuse_modes':['SAME_ASSET_VARIANT_COPY']})
            assert relationship.status_code==200,relationship.text
            rid=relationship.json()['id']
            assert client.get('/api/profile-relationships').json()[0]['id']==rid
            assert client.post('/api/profile-relationships',json={'source_profile_id':'p','target_profile_id':'other'}).status_code==404
            assert client.post('/api/profile-relationships',json={'source_profile_id':'p','target_profile_id':'c','token_reference':'secret'}).status_code==422
            assert client.get(f'/api/profile-relationships/{rid}',headers={'X-Workspace-ID':'other'}).status_code==404
            payload=req().model_dump(mode='json')
            response=client.post('/api/content-runs',json=payload)
            assert response.status_code==200,response.text
            run_id=response.json()['id']
            payload['target_profile_ids']=['p','b','c','b']
            assert client.post('/api/content-runs',json=payload).json()['id']==run_id
            listed=client.get('/api/content-runs').json()
            assert [r['id'] for r in listed]==[run_id]
            assert client.post(f'/api/content-runs/{run_id}/pause').json()['status']=='PAUSED'
            assert client.post(f'/api/content-runs/{run_id}/resume').status_code==200
            assert client.get(f'/api/content-runs/{run_id}',headers={'X-Workspace-ID':'other'}).status_code==404
            member=db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id=='w',WorkspaceMember.user_id=='u'));member.role='viewer';db.commit()
            assert client.post('/api/content-runs',json=req(request_key='viewer').model_dump(mode='json')).status_code==404
            assert client.patch(f'/api/profile-relationships/{rid}',json={'revision':1,'enabled':False}).status_code==404
            assert client.post(f'/api/content-runs/{run_id}/cancel').status_code==404
    finally:main.app.dependency_overrides.clear()


def test_incompatible_target_audience_does_not_get_reuse_by_media_match_alone(env):
    db,_,ctx,*_=env;relate(env)
    db.get(Profile,'b').description='Healthcare advice';db.get(BrandKit,'b').category='Medicine';db.commit()
    run=content_runs.create(db,ctx,req())
    assert not content_runs.describe(db,run)['reuse_opportunities']


def test_fewer_outputs_than_profiles_retains_zero_allocation_without_fake_work(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(target_count=1));work(db)
    result=content_runs.describe(db,run)
    assert sum(result['allocation'].values())==1 and result['review_ready']==1
    assert len(multi.children(db,run))==1 and len(result['per_profile'])==3
    assert len([p for p in result['per_profile'] if p['run_id'] is None and p['allocated']==0])==2


def test_workspace_request_identity_conflicts_when_anchor_changes(env):
    db,_,ctx,*_=env
    content_runs.create(db,ctx,req(target_profile_ids=['p']))
    with pytest.raises(ValueError,match='different request'):content_runs.create(db,ctx,req(target_profile_ids=['b','p']))
    assert len(db.scalars(select(ContentSession)).all())==1


def test_calendar_comparison_uses_profile_timezones(env):
    db,_,ctx,*_=env
    relate(env)
    db.get(ProfilePolicy,'b').audience_timezone='America/New_York';db.commit()
    post=scheduled(db,'b',hour=12) # 18:10 Warsaw in November
    run=content_runs.create(db,ctx,req(target_profile_ids=['p'],target_count=1));work(db)
    warnings=content_runs.describe(db,run)['calendar_warnings']
    assert any(w['code']=='COORDINATION_ADJUSTED' for w in warnings)
    assert post.publish_at==datetime(2030,11,11,12,10)


def test_profile_identity_defaults_remain_separate_for_artifact_children(env):
    from test_identity_character_library import character
    from app.services import identities
    db,_,ctx,*_=env
    a=character(db,ctx,slug='owner-p')
    b=character(db,ctx,slug='owner-b',initial_profile_id='b')
    identities.set_default(db,ctx,'p',a.id);identities.set_default(db,ctx,'b',b.id)
    run=content_runs.create(db,ctx,req(output_type='SCRIPT',target_count=3));work(db)
    selected={}
    for child in multi.children(db,run):
        selected[child.profile_id]=json.loads(child.context_json)['_identity_binding'].get('identity_profile_id')
    assert selected=={'p':a.id,'b':b.id,'c':None}
    for artifact in db.scalars(select(ProductionArtifact)).all():
        assert artifact.identity_profile_id==selected[artifact.profile_id]


def test_calendar_projection_excludes_archived_and_whitelists_distribution_state(env):
    db,_,ctx,*_=env;relate(env)
    live=scheduled(db,'b');archived=scheduled(db,'b',10);archived.review_state='ARCHIVED'
    db.add(PostDistribution(post_id=live.id,profile_id='b',platform='facebook',state='REMOTE_SCHEDULED',
        intended_at=live.publish_at,account_id='PRIVATE-ACCOUNT',remote_id='PRIVATE-REMOTE',connection_id=777));db.commit()
    run=content_runs.create(db,ctx,req(target_profile_ids=['p']))
    evidence=content_runs.describe(db,run)['coordination']['calendar_context'][0]['calendar']['items']
    assert [item['id'] for item in evidence]==[live.id]
    assert evidence[0]['distribution_states']==[{'state':'REMOTE_SCHEDULED','intended_at':live.publish_at.isoformat()}]
    serialized=json.dumps(evidence)
    assert 'PRIVATE-ACCOUNT' not in serialized and 'PRIVATE-REMOTE' not in serialized and 'connection_id' not in serialized


def test_unrelated_workspace_edges_do_not_consume_a_run_coordination_budget(env):
    db,_,ctx,*_=env
    ids=[f'unrelated-{i}' for i in range(12)]
    for pid in ids:db.add(Profile(id=pid,workspace_id='w',name=pid))
    db.flush()
    for source in ids:
        for target in ids:
            if source!=target:db.add(ProfileRelationship(workspace_id='w',source_profile_id=source,target_profile_id=target,enabled=True,calendar_context_enabled=True))
    db.commit()
    run=content_runs.create(db,ctx,req(target_profile_ids=['p'],target_count=1))
    assert not content_runs.describe(db,run)['coordination']['calendar_context']
