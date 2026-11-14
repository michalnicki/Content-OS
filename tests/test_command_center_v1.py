"""Command Center is a tenant-scoped read model of the canonical workflow."""
import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import (ContentSession, ContentItem, EditorialSlot, PipelineJob, Post, Profile,
    ProfilePolicy, ProductionArtifact, ProviderConnection, ResearchSignal, ReviewOption, WorkspaceMember)
from app.services import command_center as cc, content_runs, multi_profile, review_service
from app.services.tenancy import TenantContext
from app.services.time_utils import local_now
from test_content_runs import setup
from test_multi_profile_orchestration import env, req, work, relate


def view(env):
    db, _, ctx, *_ = env
    return cc.build(db, ctx)


def test_empty_is_truthful_and_wave1_contract_retained(env):
    data=view(env)
    assert data['content_runs']['items']==[] and data['review']['waiting']==0
    assert data['production']['total']==0 and not data['research']['items']
    assert data['learnings']['items']==[] and data['learnings']['state']=='NO_PERSISTED_VALIDATED_LEARNINGS'
    assert {'workspace','profile_states','campaigns','calendar','pipeline','ads','analytics','readiness','system_health'} <= data.keys()


def test_single_run_is_existing_session_and_projection_is_repeatable(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(target_profile_ids=['p']))
    a=view(env);b=view(env)
    assert [r['id'] for r in a['content_runs']['items']]==[run.id]
    assert a['content_runs']==b['content_runs']
    assert a['content_runs']['items'][0]['requested_count']==6
    assert db.scalar(select(func.count(Post.id)))==0


def test_group_once_frozen_allocation_and_reuse_planning_only(env):
    db,_,ctx,*_=env;relate(env)
    run=content_runs.create(db,ctx,req());expected=content_runs.describe(db,run)
    data=view(env);items=data['content_runs']['items']
    assert [r['id'] for r in items]==[run.id]
    assert items[0]['allocation']==expected['allocation'] and sum(items[0]['allocation'].values())==6
    assert len(items[0]['per_profile'])==3
    assert items[0]['reuse']==dict(potential=len(expected['reuse_opportunities']),executed=0,mode='PLANNING_ONLY')
    assert data['pipeline']['active_sessions']==1


def test_group_progress_review_is_canonical_and_produces_no_posts(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req());work(db)
    data=view(env);r=data['content_runs']['items'][0]
    assert r['review_ready']==6 and r['produced']==6
    assert data['review']['waiting']==sum(review_service.feed(db,p)['remaining'] for p in ('p','b','c'))==6
    assert sum(p['produced'] for p in r['per_profile'])==6
    assert db.scalar(select(func.count(Post.id)))==0


def test_current_run_failure_and_gap_visible_not_old_successful_retry(env):
    db,_,ctx,*_=env;run=content_runs.create(db,ctx,req(target_profile_ids=['p']))
    job=db.scalar(select(PipelineJob).where(PipelineJob.session_id==run.id));job.status='FAILED';job.error='QA unavailable'
    slot=EditorialSlot(profile_id='p',session_id=run.id,slot_key='gap',scheduled_for=local_now(),theme='Food',status='QUALITY_GAP');db.add(slot);db.commit()
    data=view(env)
    assert data['content_runs']['items'][0]['per_profile'][0]['gap_count']==1
    assert any(b['code']=='RUN_GAP' and b['run_id']==run.id for b in data['blockers']['items'])
    assert any(b.get('reason')=='QA unavailable' for b in data['blockers']['items'])
    job.status='DONE';db.commit()
    assert not any(b.get('reason')=='QA unavailable' for b in view(env)['blockers']['items'])


def test_manual_review_and_alternative_counted_once(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(target_profile_ids=['p']));work(db)
    slot=db.scalar(select(EditorialSlot).where(EditorialSlot.session_id==run.id))
    db.add(ReviewOption(slot_id=slot.id,profile_id='p',option_no=99,status='READY',caption='Alternative'))
    db.add(Post(profile_id='p',title='Manual',status='WAITING_FOR_HUMAN',review_state='IN_REVIEW'));db.commit()
    assert view(env)['review']['waiting']==review_service.feed(db,'p')['remaining']==7


@pytest.mark.parametrize('status',['TO_PRODUCE','READY_FOR_APPROVAL','MEDIA_RECEIVED','BLOCKED','QA_PENDING','IN_PRODUCTION'])
def test_real_production_waits_visible(env,status):
    db,_,ctx,*_=env
    item=ContentItem(workspace_id='w',profile_id='p',item_key='manual',title='Shoot');db.add(item);db.flush()
    artifact=ProductionArtifact(workspace_id='w',profile_id='p',content_item_id=item.id,artifact_key='initial',artifact_type='SCRIPT',title='Record a Reel',status=status,blocker='Need recording' if status=='BLOCKED' else '')
    db.add(artifact);db.commit()
    data=view(env)
    assert data['production']['by_status']=={status:1}
    assert data['production']['items'][0]['id']==artifact.id
    assert db.scalar(select(func.count(Post.id)))==0


def test_calendar_factual_approved_dated_only_profile_timezone(env):
    db,_,_,*_=env
    for status,review,days in [('SCHEDULED','APPROVED',1),('APPROVED','APPROVED',2),('REJECTED','APPROVED',1),('SCHEDULED','IN_REVIEW',1),('SCHEDULED','APPROVED',-1),('SCHEDULED','APPROVED',16)]:
        db.add(Post(profile_id='p',title='Calendar',status=status,review_state=review,publish_at=local_now()+timedelta(days=days)))
    db.commit();row=next(r for r in view(env)['calendar']['profiles'] if r['profile_id']=='p')
    assert (row['scheduled'],row['approved'],row['total'])==(1,1,2)


@pytest.mark.parametrize('enabled',[False,True])
def test_autonomy_is_not_publishing_and_read_creates_no_cycles(env,monkeypatch,enabled):
    db,_,_,*_=env;monkeypatch.setenv('CONTENT_OS_AUTONOMY_ENABLED',str(enabled).lower())
    policy=db.get(ProfilePolicy,'p');policy.autonomy_enabled=True;policy.publishing_enabled=False;db.commit()
    data=view(env);row=next(r for r in data['autonomy']['profiles'] if r['profile_id']=='p')
    assert data['autonomy']['global_enabled']==enabled and row['autonomy_enabled']
    assert not row['publishing_enabled']
    assert db.scalar(select(func.count(ContentSession.id)))==0


def test_research_bounded_recent_with_provenance_no_foreign(env):
    db,_,_,*_=env
    for i in range(25):db.add(ResearchSignal(profile_id='p',topic=f'Signal {i}',source='calendar',confidence=.8,observed_at=datetime.utcnow()))
    db.add(ResearchSignal(profile_id='p',topic='Stale',source='archive',observed_at=datetime.utcnow()-timedelta(days=45)))
    db.add(ResearchSignal(profile_id='other',topic='Foreign',source='private'));db.commit()
    data=view(env)['research'];assert len(data['items'])==12
    assert all(r['profile_id']=='p' and r['source']=='calendar' and r['confidence']==.8 for r in data['items'])


def test_provider_degraded_workspace_wide_and_secret_safe(env):
    db,_,_,*_=env
    db.add(ProviderConnection(workspace_id='w',profile_id=None,provider='drive',status='degraded',last_error='Reauthorize',token_reference='secret-store-key'))
    db.add(ProviderConnection(workspace_id='other',profile_id='other',provider='foreign',status='error'));db.commit()
    data=view(env)
    assert len(data['provider_connections'])==1
    assert data['system']['state']=='warning'
    assert 'secret-store-key' not in json.dumps(data,default=str)
    assert any(b['code']=='PROVIDER_ATTENTION' and b['provider']=='drive' for b in data['blockers']['items'])


def test_projection_has_no_network_model_or_generation_calls(env,monkeypatch):
    import httpx
    monkeypatch.setattr(httpx,'get',lambda *a,**k:pytest.fail('network read'))
    monkeypatch.setattr(httpx,'post',lambda *a,**k:pytest.fail('network write'))
    view(env)


def test_foreign_runs_artifacts_profiles_excluded(env):
    db,_,_,*_=env
    ctx=TenantContext('u','other','owner')
    content_runs.create(db,ctx,req(target_profile_ids=['other'],request_key='foreign'))
    item=ContentItem(workspace_id='other',profile_id='other',item_key='private',title='Private');db.add(item);db.flush()
    db.add(ProductionArtifact(workspace_id='other',profile_id='other',content_item_id=item.id,artifact_key='private',artifact_type='SCRIPT',title='Private'));db.commit()
    data=view(env)
    assert 'other' not in [p['id'] for p in data['workspace']['profiles']]
    assert not data['content_runs']['items'] and not data['production']['items']


def test_active_runs_precede_recent_and_response_bounded(env):
    db,_,ctx,*_=env
    old=content_runs.create(db,ctx,req(target_profile_ids=['p'],request_key='old'));old.updated_at=datetime(2020,1,1);db.commit()
    for i in range(23):
        row=content_runs.create(db,ctx,req(target_profile_ids=['p'],request_key=f'run-{i}'));row.status='CANCELLED';db.commit()
    data=view(env)['content_runs'];assert len(data['items'])==20 and data['total']==24
    assert data['items'][0]['id']==old.id


def test_controls_disable_synchronous_and_resume_paused(env):
    db,_,ctx,*_=env;run=content_runs.create(db,ctx,req())
    child=multi_profile.children(db,run)[0];job=db.scalar(select(PipelineJob).where(PipelineJob.session_id==child.id));job.status='RUNNING';db.commit()
    r=view(env)['content_runs']['items'][0];assert r['controls']==[] and r['controls_blocked']
    job.status='PENDING';db.commit();content_runs.control(db,run,'pause')
    assert view(env)['content_runs']['items'][0]['controls']==['resume','cancel']


def test_api_workspace_role_creation_replay_controls_and_read_only_projection(env,monkeypatch):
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
            assert client.get('/api/workspaces/other/command-center').status_code==404
            assert client.get('/api/workspaces/w/command-center',headers={'X-Workspace-ID':'other'}).status_code==404
            payload=req().model_dump(mode='json')
            response=client.post('/api/content-runs',json=payload);assert response.status_code==200,response.text
            run=response.json();assert sum(run['allocation'].values())==6
            assert client.post('/api/content-runs',json=payload).json()['id']==run['id']
            data=client.get('/api/workspaces/w/command-center').json();assert len(data['content_runs']['items'])==1
            for action,status in [('pause','PAUSED'),('resume','QUEUED'),('cancel','CANCELLED')]:
                r=client.post(f"/api/content-runs/{run['id']}/{action}");assert r.status_code==200,r.text
                assert r.json()['status']==status
            member=db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id=='w'));member.role='viewer';db.commit()
            assert not client.get('/api/workspaces/w/command-center').json()['can_mutate']
            assert client.post('/api/content-runs',json={**payload,'request_key':'viewer'}).status_code==404
            for action in ['pause','resume','cancel']:assert client.post(f"/api/content-runs/{run['id']}/{action}").status_code==404
            assert db.scalar(select(func.count(Post.id)))==0
    finally:main.app.dependency_overrides.clear()


def test_restart_and_refresh_do_not_duplicate_durable_work(env):
    db,factory,ctx,*_=env
    root=content_runs.create(db,ctx,req())
    before=view(env)['content_runs']
    with factory() as restarted:
        assert cc.build(restarted,ctx)['content_runs']==before
        assert content_runs.create(restarted,ctx,req()).id==root.id
        assert restarted.scalar(select(func.count(ContentSession.id)))==4


def test_cancelled_run_does_not_keep_historical_failure_in_attention(env):
    db,_,ctx,*_=env;row=content_runs.create(db,ctx,req(target_profile_ids=['p']))
    job=db.scalar(select(PipelineJob).where(PipelineJob.session_id==row.id));job.status='FAILED';job.error='Old error';db.commit()
    content_runs.control(db,row,'cancel')
    assert not any(b.get('reason')=='Old error' for b in view(env)['blockers']['items'])


@pytest.mark.parametrize('status',['REVIEW','REJECTED','CANCELLED'])
def test_closed_production_not_open_workload(env,status):
    db,_,ctx,*_=env
    item=ContentItem(workspace_id='w',profile_id='p',item_key='finished',title='History');db.add(item);db.flush()
    db.add(ProductionArtifact(workspace_id='w',profile_id='p',content_item_id=item.id,artifact_key='initial',artifact_type='SCRIPT',title='History',status=status));db.commit()
    assert view(env)['production']['total']==0


def test_queued_artifact_outputs_are_not_reported_as_failed_gaps(env):
    db,_,ctx,*_=env
    run=content_runs.create(db,ctx,req(output_type='SCRIPT'))
    data=view(env);root=data['content_runs']['items'][0]
    assert root['gap_count']==0 and all(p['gap_count']==0 for p in root['per_profile'])
    assert not any(b['code']=='RUN_GAP' for b in data['blockers']['items'])
    child=multi_profile.children(db,run)[0]
    stage=db.scalar(select(PipelineJob).where(PipelineJob.session_id==child.id,PipelineJob.job_type=='ARTIFACT_PLAN'))
    stage.status='FAILED';stage.error='Planner could not produce scripts';db.commit()
    assert view(env)['content_runs']['items'][0]['gap_count']==2



def test_single_artifact_completed_progress_and_controls_are_truthful(env):
    db,_,ctx,*_=env
    content_runs.create(db,ctx,req(target_profile_ids=['p'],output_type='SCRIPT'))
    work(db)
    run=view(env)['content_runs']['items'][0]
    assert run['produced']==run['per_profile'][0]['produced']==6
    assert run['gap_count']==0 and run['controls']==[]
    assert db.scalar(select(func.count(Post.id)))==0


def test_raw_performance_is_not_fabricated_as_validated_learning(env):
    from app.models import PerformanceSnapshot
    db,_,_,*_=env
    db.add(PerformanceSnapshot(profile_id='p',platform='instagram',external_content_id='evidence-only',reach=100));db.commit()
    data=view(env)
    assert data['analytics']['organic_performance']['records']==1
    assert data['learnings']==dict(items=[],state='NO_PERSISTED_VALIDATED_LEARNINGS')
