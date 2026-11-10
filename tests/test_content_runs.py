import json
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (Asset, ContentSession, EditorialSlot, PipelineJob, Post, Profile,
                        ProfilePolicy, ReviewOption, SlotAsset)
from app.services import (autonomy, content_runs, job_queue, job_runner, quality_orchestrator,
                          session_planner)
from app.services.tenancy import TenantContext, TenantAccessDenied


@pytest.fixture
def setup(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'runs.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    db = factory()
    db.add_all([Profile(id="p", workspace_id="w", name="Food", description="food"),
                Profile(id="other", workspace_id="other", name="Other")])
    db.add(ProfilePolicy(profile_id="p", generation_mode="existing_media",
                         allowed_formats_json='["photo"]', daily_post_cap=3,
                         publishing_enabled=True, autonomy_enabled=False))
    for i in range(20):
        path = tmp_path / f"{i}.png"
        Image.new("RGB", (16, 16), (i, 10, 30)).save(path)
        db.add(Asset(profile_id="p", source="local_folder", path=str(path), filename=path.name,
                     content_hash=str(i), media_type="image", ai_score=90,
                     tags=json.dumps({"vision": {"subject": f"food plate {i}", "tags": ["food"], "issues": []}})))
    db.commit()
    context = TenantContext(user_id="u", workspace_id="w", role="owner")
    strategy = dict(frequency={"target_posts": 20}, allocation={"experiment": 1},
                    themes=[{"theme": "food", "priority_score": 1}], formats={})
    monkeypatch.setattr(session_planner, "build_strategy", lambda *a: strategy)
    monkeypatch.setattr(job_runner.strategy_engine, "build_strategy", lambda *a: strategy)
    monkeypatch.setattr(job_runner.lmstudio_manager, "restore_for_ai_stage", lambda *a: {})
    monkeypatch.setattr(job_runner.library_indexer, "process_batch", lambda *a: {"processed": 0})
    monkeypatch.setenv("CONTENT_OS_PLANNER_MODEL", "test-local-model")
    from app.services import creative_planner, media_intelligence
    monkeypatch.setattr(media_intelligence.embedding_service, "semantic_scores", lambda *a, **k: {})
    def llm(url, **kwargs):
        payload=json.loads(kwargs["json"]["messages"][-1]["content"])
        if "slots" in payload:
            assert payload["operator_brief"] == "Prepare 20 food posts"
            data={"slots": [{"slot_id": s["slot_id"], "media_query": "food", "visual_concept": "food plate"} for s in payload["slots"]]}
        else:
            assert all(o["assets"] for o in payload["options"])
            data={"items": [{"option_id": o["option_id"], "caption": "Food prepared with care"} for o in payload["options"]]}
        response=Mock()
        response.json.return_value={"choices": [{"message": {"content": json.dumps(data)}}]}
        return response
    monkeypatch.setattr(creative_planner.httpx, "post", llm)
    # Publication transport must never be reached, even with publishing enabled.
    from app.services import meta_api
    monkeypatch.setattr(meta_api, "_request", Mock(side_effect=AssertionError("provider write/read forbidden")))
    yield db, factory, context
    db.close(); engine.dispose()


def request(**kw):
    return content_runs.RunRequest(target_profile_ids=["p"], brief="Prepare 20 food posts",
                                   target_count=20, request_key="one", **kw)


def drain(db):
    for _ in range(250):
        job=job_queue.claim_next(db, operator_only=True)
        if not job:
            return
        try:
            job_runner.run_job(db,job)
        except Exception:
            if job.status=="PENDING":
                job.not_before=None;db.commit()
        job_queue.refresh_session_status(db,db.get(ContentSession,job.session_id))
    pytest.fail("unbounded queue")


def test_batch_reaches_review_without_publish_and_replay_is_noop(setup):
    db,factory,context=setup
    manual=Post(profile_id="p",caption="manual",status="DRAFT")
    db.add(manual);db.commit()
    run=content_runs.create(db,context,request())
    assert content_runs.create(db,context,request()).id==run.id
    assert len(content_runs.describe(db,run)["jobs"])==8
    drain(db)
    result=content_runs.describe(db,run)
    assert result["review_ready"]==20, result
    assert result["planned_count"]==20
    assert len(result["jobs"])==68
    assert result["status"]=="WAITING_FOR_HUMAN"
    ids=result["review_ids"]
    job=db.scalar(select(PipelineJob).where(PipelineJob.session_id==run.id,PipelineJob.job_type=="QUALITY"))
    job_runner.run_job(db,job)
    content_runs.recover(db)
    drain(db)
    assert content_runs.describe(db,run)["review_ids"]==ids
    assert db.scalars(select(Post)).all()==[manual]
    assert manual.caption=="manual"
    assert len(set(result["artifact_ids"]))==20


def test_restart_claimed_plan_and_pause_cancel_preserve_outputs(setup):
    db,factory,ctx=setup
    run=content_runs.create(db,ctx,request())
    job=job_queue.claim_next(db,operator_only=True)
    run_id=run.id
    db.close()
    db=factory()
    content_runs.recover(db)
    run=db.get(ContentSession,run_id)
    content_runs.control(db,run,"pause")
    assert job_queue.claim_next(db,operator_only=True) is None
    content_runs.control(db,run,"resume")
    drain(db)
    ids=content_runs.describe(db,run)["review_ids"]
    option=db.get(ReviewOption,ids[0]);option.status="APPROVED";db.commit()
    content_runs.control(db,run,"cancel")
    assert db.get(ReviewOption,ids[0]).status=="APPROVED"
    assert len(db.scalars(select(ReviewOption)).all())==20
    assert job_queue.claim_next(db,operator_only=True) is None
    with pytest.raises(ValueError):content_runs.control(db,run,"resume")
    db.close()


def test_item_failure_and_copy_gap_do_not_fake_success(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    original=job_runner.media_worker.execute_media_job
    def media(db,job):
        if job.job_key.endswith("-1"):
            raise RuntimeError("broken image")
        return original(db,job)
    monkeypatch.setattr(job_runner.media_worker,"execute_media_job",media)
    original_copy=job_runner.copy_agent.write_slot_copy
    def copy(db,slot):
        if slot.id==2:raise RuntimeError("local LM unavailable")
        return original_copy(db,slot)
    monkeypatch.setattr(job_runner.copy_agent,"write_slot_copy",copy)
    drain(db)
    result=content_runs.describe(db,run)
    assert result["review_ready"]==18,result
    assert {g["state"] for g in result["gaps"]}=={"MEDIA_GAP","COPY_GAP"}
    assert result["failed_count"]==2


def test_scope_request_conflict_and_approval_stage_boundary(setup):
    db,_,ctx=setup
    with pytest.raises(TenantAccessDenied):
        content_runs.create(db,ctx,content_runs.RunRequest(target_profile_ids=["other"],brief="x",target_count=1,request_key="x"))
    run=content_runs.create(db,ctx,request())
    with pytest.raises(ValueError):
        content_runs.create(db,ctx,request(horizon_days=22))
    other=TenantContext(user_id="v",workspace_id="other",role="owner")
    with pytest.raises(TenantAccessDenied):content_runs.get(db,other,run.id)
    job=PipelineJob(session_id=run.id,profile_id="p",job_key="publish",job_type="PUBLISH")
    db.add(job);db.commit()
    with pytest.raises(RuntimeError,match="terminates at Review"):job_runner.run_job(db,job)


def test_ambiguous_generation_is_never_requeued(setup):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    job=PipelineJob(session_id=run.id,profile_id="p",job_key="comfy",job_type="MEDIA_SELECT_OR_GENERATE",
                    status="RUNNING",payload_json='{"mode":"fixed_comfy_session","slot_ids":[]}')
    db.add(job);db.commit()
    content_runs.recover(db)
    assert job.status=="FAILED"
    with pytest.raises(RuntimeError,match="cannot be replayed"):job_runner.run_job(db,job)


def test_operator_api_to_review_and_workspace_isolation(setup,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("CONTENT_OS_PIPELINE_WORKER_ENABLED","false")
    monkeypatch.setenv("CONTENT_OS_META_RECONCILE_ENABLED","false")
    from app.models import User, Workspace, WorkspaceMember
    db,factory,ctx=setup
    db.add_all([User(id="u",email="u@example.invalid",display_name="U"),
                Workspace(id="w",name="W",slug="w"),
                Workspace(id="other",name="Other",slug="other")])
    db.flush()
    db.add(WorkspaceMember(user_id="u",workspace_id="w",role="owner"));db.commit()
    monkeypatch.setattr(main,"SessionLocal",factory)
    monkeypatch.setattr(main,"configured_fake_identity",lambda:("u","w"))
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            payload=request().model_dump(mode="json")
            response=client.post("/api/content-runs",json=payload)
            assert response.status_code==200,response.text
            rid=response.json()["id"]
            assert client.post("/api/content-runs",json=payload).json()["id"]==rid
            assert client.get(f"/api/content-runs/{rid}",headers={"X-Workspace-ID":"other"}).status_code==404
            foreign={**payload,"target_profile_ids":["other"]}
            assert client.post("/api/content-runs",json=foreign).status_code==404
            assert client.post(f"/api/content-runs/{rid}/pause").json()["status"]=="PAUSED"
            assert client.post(f"/api/content-runs/{rid}/resume").status_code==200
            drain(db)
            result=client.get(f"/api/content-runs/{rid}").json()
            assert result["review_ready"]==20,result
            before=result["review_ids"]
            assert client.post("/api/content-runs",json=payload).json()["id"]==rid
            content_runs.recover(db);drain(db)
            replay=client.get(f"/api/content-runs/{rid}").json()
            assert replay["review_ids"]==before and replay["review_ready"]==20
            assert len(replay["jobs"])==68
            assert db.scalar(select(Post.id).where(Post.profile_id=="p")) is None
            assert len(client.get("/api/content-runs").json())==1
            feed=client.get("/api/review/p/feed").json()
            assert feed["remaining"]==20 and feed["items"][0]["origin"]=="content_run"
            assert client.get("/api/review/other/feed").status_code==404
            first,second=before[:2]
            assert client.patch(f"/api/review/options/{first}",json={"caption":"Latest accepted copy"}).status_code==200
            decision=client.post(f"/api/review/options/{first}/approve")
            assert decision.status_code==200,decision.text
            pid=decision.json()["post_id"]
            assert client.post(f"/api/review/options/{first}/approve").json()["post_id"]==pid
            assert client.post(f"/api/review/options/{second}/reject").status_code==200
            assert client.post(f"/api/review/options/{second}/reject").status_code==200
            content_runs.recover(db)
            assert client.get("/api/review/p/feed").json()["remaining"]==18
            approved=db.get(Post,pid)
            assert approved.caption=="Latest accepted copy" and approved.review_state=="APPROVED"
            assert approved.publish_at is not None
            assert len(db.scalars(select(Post).where(Post.profile_id=="p")).all())==1
            assert client.post(f"/api/content-runs/{rid}/cancel").json()["status"]=="CANCELLED"
    finally:
        main.app.dependency_overrides.clear()


def test_missing_real_media_is_quality_gap(setup):
    from pathlib import Path
    db,_,ctx=setup
    for asset in db.scalars(select(Asset)).all():Path(asset.path).unlink()
    run=content_runs.create(db,ctx,request())
    drain(db)
    result=content_runs.describe(db,run)
    assert result["review_ready"]==0
    assert result["quality_gap"]==20
    assert result["status"]=="COMPLETED_WITH_GAPS"


def test_recovery_after_committed_quality_preserves_candidate_ids(setup):
    db,factory,ctx=setup
    run=content_runs.create(db,ctx,request())
    while True:
        job=job_queue.claim_next(db,operator_only=True)
        assert job
        job_runner.run_job(db,job)
        if job.job_type=="QUALITY":break
    ids=list(db.scalars(select(ReviewOption.id)).all())
    job.status="RUNNING";db.commit()
    db.close();db=factory()
    content_runs.recover(db)
    drain(db)
    assert set(ids).issubset(set(db.scalars(select(ReviewOption.id)).all()))
    assert len(db.scalars(select(ReviewOption)).all())==20
    assert all(o.status=="READY" for o in db.scalars(select(ReviewOption)).all())
    db.close()


def test_migration_preserves_existing_sessions(tmp_path):
    from app.services import db_migrations
    engine=create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE content_sessions (id INTEGER PRIMARY KEY, profile_id TEXT, goal TEXT, context_json TEXT)")
        conn.exec_driver_sql("INSERT INTO content_sessions VALUES (1,'p','operator work','{}')")
        before=tuple(conn.exec_driver_sql("SELECT * FROM content_sessions").one())
        db_migrations._content_run_request(conn)
        db_migrations._content_run_request(conn)
        after=tuple(conn.exec_driver_sql("SELECT id,profile_id,goal,context_json FROM content_sessions").one())
        assert before==after
        assert conn.exec_driver_sql("SELECT request_key FROM content_sessions").scalar() is None
    engine.dispose()


def test_critical_stage_failure_blocks_dependents(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    monkeypatch.setattr(job_runner.strategy_engine,"build_strategy",Mock(side_effect=RuntimeError("missing evidence/model")))
    drain(db)
    assert run.status=="ERROR"
    assert content_runs.describe(db,run)["current_stage"]=="STRATEGY"
    assert db.scalar(select(EditorialSlot)) is None
    assert db.scalar(select(ReviewOption)) is None
    assert content_runs.describe(db,run)["errors"]


def test_global_quality_dependency_failure_is_gap(setup,monkeypatch):
    db,_,ctx=setup
    run=content_runs.create(db,ctx,request())
    def restore(stage):
        if stage=="quality":raise RuntimeError("QA unavailable")
        return {}
    monkeypatch.setattr(job_runner.lmstudio_manager,"restore_for_ai_stage",restore)
    drain(db)
    result=content_runs.describe(db,run)
    assert result["review_ready"]==0
    assert result["quality_gap"]==20
    assert result["status"]=="COMPLETED_WITH_GAPS"


def test_unsupported_generation_format_does_not_fall_back_to_photo(setup):
    db,_,ctx=setup
    policy=db.get(ProfilePolicy,"p")
    policy.generation_mode="fixed_comfy_workflow"
    policy.allowed_formats_json='["reel"]'
    db.commit()
    run=content_runs.create(db,ctx,request())
    drain(db)
    assert run.status=="ERROR"
    assert db.scalar(select(EditorialSlot)) is None
    assert "No supported production format" in str(content_runs.describe(db,run)["errors"])
