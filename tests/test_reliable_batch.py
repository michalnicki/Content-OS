import json
from datetime import datetime
from unittest.mock import Mock

from sqlalchemy import select

from app.models import ContentSession, EditorialSlot, PipelineJob, ReviewOption
from app.services import content_runs, job_queue, job_runner, review_service, autonomy
from app.services.job_errors import TerminalJobError
from test_content_runs import setup, request, drain


def test_backoff_does_not_block_other_slots_from_review(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    original=job_runner.media_worker.execute_media_job
    def media(db,job):
        if job.job_key=='media-slot-1':raise RuntimeError('temporary media failure')
        return original(db,job)
    monkeypatch.setattr(job_runner.media_worker,'execute_media_job',media)
    # Do not advance retry timers: unrelated work must finish while slot 1 waits.
    for _ in range(100):
        job=job_queue.claim_next(db,operator_only=True)
        if not job:break
        try:job_runner.run_job(db,job)
        except RuntimeError:pass
        job_queue.refresh_session_status(db,run)
    result=content_runs.describe(db,run)
    assert result['review_ready']==19
    assert result['waiting_slots']==1
    waiting=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='media-slot-1'))
    assert waiting.attempts==1 and waiting.not_before>datetime.utcnow()
    assert len(review_service.list_review_groups(db,'p'))==19
    monkeypatch.setattr(job_runner.media_worker,'execute_media_job',original)
    waiting.not_before=None;db.commit()
    drain(db)
    assert content_runs.describe(db,run)['review_ready']==20
    assert waiting.attempts==2


def test_copy_retry_reuses_quality_and_committed_options(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    original=job_runner.copy_agent.write_slot_copy
    calls={}
    def copy(db,slot):
        calls[slot.id]=calls.get(slot.id,0)+1
        if slot.id==1 and calls[slot.id]==1:raise RuntimeError('LM temporarily offline')
        return original(db,slot)
    monkeypatch.setattr(job_runner.copy_agent,'write_slot_copy',copy)
    drain(db)
    assert content_runs.describe(db,run)['review_ready']==20
    assert calls[1]==2 and all(v==1 for k,v in calls.items() if k!=1)
    assert len(db.scalars(select(ReviewOption)).all())==20
    assert db.scalar(select(PipelineJob).where(PipelineJob.job_key=='copy-slot-1')).attempts==2


def test_terminal_copy_error_is_visible_and_never_loops(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    original=job_runner.copy_agent.write_slot_copy
    def copy(db,slot):
        if slot.id==1:raise TerminalJobError('invalid persisted contract')
        return original(db,slot)
    monkeypatch.setattr(job_runner.copy_agent,'write_slot_copy',copy)
    drain(db)
    result=content_runs.describe(db,run)
    assert result['automation_complete'] and result['partially_failed']
    assert result['failed_slots']==1 and result['review_ready']==19
    failed=db.scalar(select(PipelineJob).where(PipelineJob.job_key=='copy-slot-1'))
    assert failed.status=='FAILED' and failed.attempts==1
    assert result['slots'][0]['errors'][0]['retryable'] is False
    assert job_queue.claim_next(db,operator_only=True) is None
    assert len(review_service.list_review_groups(db,'p'))==19


def test_restart_after_copy_commit_and_queued_jobs_reuses_review(setup):
    db,factory,ctx=setup
    run=content_runs.create(db,ctx,request())
    while True:
        job=job_queue.claim_next(db,operator_only=True)
        job_runner.run_job(db,job)
        if job.job_type=='COPY' and 'depends_on' in json.loads(job.payload_json):break
    slot_id=json.loads(job.payload_json)['slot_id']
    before=db.scalars(select(ReviewOption.id).where(ReviewOption.slot_id==slot_id)).all()
    job.status='RUNNING';db.commit();rid=run.id
    db.close();db=factory()
    content_runs.recover(db)
    drain(db)
    assert db.scalars(select(ReviewOption.id).where(ReviewOption.slot_id==slot_id)).all()==before
    assert content_runs.create(db,ctx,request()).id==rid
    assert content_runs.describe(db,db.get(ContentSession,rid))['review_ready']==20
    assert len(db.scalars(select(PipelineJob)).all())==68
    db.close()


def test_waiting_comfy_collection_recovery_never_resubmits(setup,monkeypatch):
    db,factory,ctx=setup
    run=content_runs.create(db,ctx,request())
    # Known generation receipt survives process restart. Collector errors retry only reads.
    job=PipelineJob(session_id=run.id,profile_id='p',job_key='generation-test',job_type='MEDIA_SELECT_OR_GENERATE',status='WAITING_EXTERNAL',payload_json=json.dumps({'mode':'fixed_comfy_session','slot_ids':[]}),result_json=json.dumps({'mode':'fixed_comfy_session','slot_batches':[{'slot_id':1,'queued':[{'prompt_id':'known-id'}]}]}))
    db.add(job);db.commit();jid=job.id
    db.close();db=factory();content_runs.recover(db)
    monkeypatch.setattr(autonomy.comfy_collector,'collect_generated_assets',Mock(side_effect=RuntimeError('history unavailable')))
    submit=Mock(side_effect=AssertionError('must never submit'))
    monkeypatch.setattr(job_runner.media_worker,'execute_media_job',submit)
    for _ in range(3):
        job=db.get(PipelineJob,jid);job.not_before=None;db.commit()
        result=autonomy.collect_external(db,operator_only=True)
        assert result['errors']
    assert job.status=='FAILED'
    assert json.loads(job.result_json)['slot_batches'][0]['queued'][0]['prompt_id']=='known-id'
    submit.assert_not_called()
    db.close()


def test_generated_intent_metadata_does_not_count_as_verified_qa(setup,monkeypatch):
    from app.models import Asset, SlotAsset
    from app.services import quality_orchestrator
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    slot=EditorialSlot(session_id=run.id,profile_id='p',slot_key='generated',scheduled_for=datetime.utcnow(),theme='food',media_query='food',format='photo',status='GENERATED')
    db.add(slot);db.flush()
    asset=db.scalar(select(Asset).order_by(Asset.id))
    asset.source='comfyui'  # Carries only intended subject/tags, even with an old numeric score.
    row=SlotAsset(slot_id=slot.id,profile_id='p',asset_id=asset.id)
    db.add(row);db.commit()
    assess=Mock(return_value={'overall_score':90,'vision':{'subject':'food','tags':['food'],'issues':[],'publishability_score':90}})
    monkeypatch.setattr(quality_orchestrator.ai_quality,'assess',assess)
    monkeypatch.setattr(quality_orchestrator.generative_qa,'available',lambda:True)
    monkeypatch.setattr(quality_orchestrator.generative_qa,'assess_generated',lambda *a:{'score':90,'hard_reject':False})
    result=quality_orchestrator.build_review_candidates(db,slot,'food')
    assess.assert_called_once()
    assert result['options']==1


def test_fixed_comfy_groups_remain_serialized_while_waiting(setup):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    for job in db.scalars(select(PipelineJob)).all():job.status='DONE'
    payload=json.dumps({'mode':'fixed_comfy_session','slot_ids':[]})
    first=PipelineJob(session_id=run.id,profile_id='p',job_key='gen-1',job_type='MEDIA_SELECT_OR_GENERATE',priority=40,status='WAITING_EXTERNAL',payload_json=payload)
    second=PipelineJob(session_id=run.id,profile_id='p',job_key='gen-2',job_type='MEDIA_SELECT_OR_GENERATE',priority=40,payload_json=payload)
    db.add_all([first,second]);db.commit()
    assert job_queue.claim_next(db,operator_only=True) is None
    first.status='DONE';db.commit()
    assert job_queue.claim_next(db,operator_only=True).id==second.id
