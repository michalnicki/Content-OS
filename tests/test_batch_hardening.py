import json
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from app.models import Asset, ContentSession, EditorialSlot, PipelineJob, ReviewOption, SlotAsset
from app.services import content_runs, job_queue, job_runner, quality_orchestrator, autonomy
from app.services.job_errors import TerminalJobError
from test_content_runs import setup, request, drain


def quality_job(db,ctx):
    run=content_runs.create(db,ctx,request())
    while True:
        job=job_queue.claim_next(db,operator_only=True)
        assert job
        if job.job_type=='QUALITY':return run,job
        job_runner.run_job(db,job)


def generated(db,ctx,monkeypatch):
    run,job=quality_job(db,ctx)
    slot=db.get(EditorialSlot,json.loads(job.payload_json)['slot_id'])
    link=db.scalar(select(SlotAsset).where(SlotAsset.slot_id==slot.id))
    asset=db.get(Asset,link.asset_id);asset.source='comfyui';db.commit()
    monkeypatch.setattr(quality_orchestrator.generative_qa,'available',lambda:True)
    visual=Mock(return_value={'overall_score':90,'vision':{'subject':'food','tags':['food'],'issues':[],'publishability_score':90}})
    gen=Mock(return_value={'score':90,'hard_reject':False})
    monkeypatch.setattr(quality_orchestrator.ai_quality,'assess',visual)
    monkeypatch.setattr(quality_orchestrator.generative_qa,'assess_generated',gen)
    return run,job,slot,link,asset,visual,gen


def test_malformed_copy_response_retries_real_parser_then_review(setup,monkeypatch):
    from app.services import copy_agent
    db,_,ctx=setup
    original=copy_agent.httpx.post
    broken=False
    def response(url,**kwargs):
        nonlocal broken
        payload=json.loads(kwargs['json']['messages'][-1]['content'])
        if 'options' in payload and not broken:
            broken=True
            r=Mock();r.json.return_value={'choices':[{'message':{'content':'{bad json'}}]}
            return r
        return original(url,**kwargs)
    monkeypatch.setattr(copy_agent.httpx,'post',response)
    run=content_runs.create(db,ctx,request())
    drain(db)
    assert content_runs.describe(db,run)['review_ready']==20
    assert db.scalar(select(PipelineJob).where(PipelineJob.job_key=='copy-slot-1')).attempts==2
    assert len(db.scalars(select(ReviewOption)).all())==20


def test_malformed_generated_qa_retries_and_budget_is_bounded(setup,monkeypatch):
    db,_,ctx=setup
    run,job,slot,link,asset,visual,gen=generated(db,ctx,monkeypatch)
    gen.side_effect=[ValueError('malformed QA JSON'),{'score':90,'hard_reject':False}]
    with pytest.raises(RuntimeError):job_runner.run_job(db,job)
    assert job.status=='PENDING'
    job.not_before=None;db.commit()
    drain(db)
    assert gen.call_count==2
    assert content_runs.describe(db,run)['review_ready']==20
    # The ordinary malformed-output ValueError is retryable, but not forever.
    copy=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='copy-slot-1'))
    copy.status='RUNNING';copy.attempts=copy.max_attempts;db.commit()
    job_queue.fail(db,copy,'still malformed')
    assert copy.status=='FAILED' and not job_queue.retryable(copy)


def test_explicit_structural_failure_runs_once(setup):
    db,_,ctx=setup
    run,job=quality_job(db,ctx)
    slot=db.get(EditorialSlot,json.loads(job.payload_json)['slot_id'])
    slot.profile_id='other';db.commit()
    with pytest.raises(TerminalJobError):job_runner.run_job(db,job)
    assert job.status=='FAILED' and job.attempts==1
    assert not job_queue.retryable(job)


def test_committed_generated_qa_receipt_survives_restart_before_options(setup,monkeypatch):
    db,factory,ctx=setup
    run,job,slot,link,asset,visual,gen=generated(db,ctx,monkeypatch)
    # Crash after per-asset QA commits, before option construction/job completion.
    bundles=quality_orchestrator._bundles
    monkeypatch.setattr(quality_orchestrator,'_bundles',Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):job_runner.run_job(db,job)
    assert json.loads(link.detail_json)['asset_hash']==asset.content_hash
    sid=slot.id;rid=run.id
    db.close();db=factory();content_runs.recover(db)
    monkeypatch.setattr(quality_orchestrator,'_bundles',bundles)
    drain(db)
    assert visual.call_count==1 and gen.call_count==1
    assert content_runs.describe(db,db.get(ContentSession,rid))['review_ready']==20
    assert len(db.scalars(select(ReviewOption).where(ReviewOption.slot_id==sid)).all())==1
    db.close()


def test_existing_generated_option_requires_receipt_and_keeps_id(setup,monkeypatch):
    db,_,ctx=setup
    run,job,slot,link,asset,visual,gen=generated(db,ctx,monkeypatch)
    option=ReviewOption(slot_id=slot.id,profile_id='p',option_no=1,status='READY',caption='old copy',asset_ids_json=json.dumps([asset.id]))
    db.add(option);slot.status='WAITING_FOR_HUMAN';db.commit();oid=option.id
    job_runner.run_job(db,job)
    assert visual.call_count==1 and gen.call_count==1
    assert db.get(ReviewOption,oid).status=='COPY_PENDING'
    assert slot.status=='QUALITY_READY'
    quality_orchestrator.build_review_candidates(db,slot,'food')
    assert gen.call_count==1
    # Changed actual media invalidates the receipt, keeping the option identity.
    asset.content_hash='replacement-hash';db.commit()
    quality_orchestrator.build_review_candidates(db,slot,'food')
    assert gen.call_count==2 and visual.call_count==2
    assert db.get(ReviewOption,oid) is not None


def test_mixed_progress_external_backoff_running_and_review(setup):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request());drain(db)
    slots=db.scalars(select(EditorialSlot).order_by(EditorialSlot.id)).all()
    # Preserve 17 completed slots; represent three independent unfinished stages.
    for slot in slots[:3]:
        slot.status='MEDIA_QUEUED'
        for option in db.scalars(select(ReviewOption).where(ReviewOption.slot_id==slot.id)).all():option.status='COPY_PENDING'
    external=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='media-slot-1'))
    external.status='WAITING_EXTERNAL';external.error='history unavailable'
    external.result_json='{"collection_failures":1}'
    external.not_before=datetime.utcnow()+timedelta(minutes=1)
    copy=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='copy-slot-2'))
    copy.status='RUNNING';copy.error='prior malformed response';copy.attempts=2
    retry=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='quality-slot-3'))
    retry.status='PENDING';retry.error='model temporarily unavailable';retry.attempts=1
    retry.not_before=datetime.utcnow()+timedelta(minutes=2)
    db.commit();job_queue.refresh_session_status(db,run)
    result=content_runs.describe(db,run)
    assert run.status=='RUNNING' and result['current_stage']=='COPY'
    assert result['review_ready']==17 and not result['partially_failed']
    first,second,third=result['slots'][:3]
    assert first['waiting_reason']=='retry_backoff' and first['retry_at']
    assert first['errors'][0]['retryable']
    assert second['state']=='processing' and second['errors'][0]['retryable']
    assert third['waiting_reason']=='retry_backoff' and third['errors'][0]['retryable']
    external.not_before=None;db.commit()
    assert content_runs.describe(db,run)['slots'][0]['waiting_reason']=='external_comfy'
    job_queue.fail(db,retry,'permanent contract failure',terminal=True)
    assert not job_queue.retryable(retry)


def test_unverified_generated_ready_option_cannot_skip_quality_via_copy(setup,monkeypatch):
    db,_,ctx=setup
    run,quality,slot,link,asset,visual,gen=generated(db,ctx,monkeypatch)
    option=ReviewOption(slot_id=slot.id,profile_id='p',option_no=1,status='READY',caption='old',asset_ids_json=json.dumps([asset.id]))
    db.add(option);slot.status='WAITING_FOR_HUMAN';quality.status='DONE';db.commit()
    copy=db.scalar(select(PipelineJob).where(PipelineJob.job_key==f'copy-slot-{slot.id}'))
    with pytest.raises(TerminalJobError):job_runner.run_job(db,copy)
    assert slot.status=='QUALITY_GAP' and option.status=='COPY_PENDING'
    assert visual.call_count==0 and gen.call_count==0
