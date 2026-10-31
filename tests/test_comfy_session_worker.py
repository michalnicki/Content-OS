import json
from datetime import datetime
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ContentSession, EditorialSlot, PipelineJob, Profile
from app.services import media_worker


def make_db():
    engine=create_engine("sqlite+pysqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine,future=True)()


def test_fixed_comfy_session_uses_one_prompt_agent_call_and_no_single_slot_id():
    db=make_db()
    db.add(Profile(
        id="modelka",name="Modelka",profile_type="ai_creator",
        description="AI creator",tone_prompt="",media_folder=""
    ))
    db.commit()
    session=ContentSession(profile_id="modelka",kind="editorial_cycle",status="PLANNED",goal="test")
    db.add(session);db.flush()
    slots=[]
    for i in range(3):
        slot=EditorialSlot(
            session_id=session.id,profile_id="modelka",slot_key=f"s{i}",status="MEDIA_QUEUED",
            scheduled_for=datetime(2026,11,2+i,18,0),theme=f"theme {i}",lane="experiment",
            format="photo",platform="instagram",objective="reach",rationale="test",
            media_query=f"theme {i}",creative_brief_json="{}",research_refs_json="[]"
        )
        db.add(slot);db.flush();slots.append(slot)
    job=PipelineJob(
        session_id=session.id,profile_id="modelka",job_key="media-ai-session-001",
        job_type="MEDIA_SELECT_OR_GENERATE",status="RUNNING",priority=40,
        payload_json=json.dumps({
            "mode":"fixed_comfy_session",
            "generation_session_no":1,
            "slot_ids":[x.id for x in slots],
            "one_llm_call_for_session":True
        })
    )
    db.add(job);db.commit()

    planned={
        "session_title":"test",
        "slots":[{
            "slot_id":slot.id,
            "session_title":slot.theme,
            "global_negative":"",
            "items":[{"key":"shot-01","positive":f"prompt {slot.id}","negative":"","seed_hint":1,"notes":""}]
        } for slot in slots]
    }
    with patch("app.services.media_worker.lmstudio_manager.restore_for_ai_stage"), \
         patch("app.services.media_worker.lmstudio_manager.unload_managed",return_value={"enabled":False}), \
         patch("app.services.media_worker.prompt_agent.build_session_prompt_batch",return_value=planned) as planner, \
         patch("app.services.media_worker.comfy_workflow.queue_batch",side_effect=lambda batch,session_id,slot_id:[{"prompt_id":f"p-{slot_id}"}]) as queue:
        result=media_worker.execute_media_job(db,job)

    planner.assert_called_once()
    assert queue.call_count==3
    assert result["mode"]=="fixed_comfy_session"
    assert result["slot_count"]==3
    assert len(result["slot_batches"])==3
    assert {x["slot_id"] for x in result["slot_batches"]}=={x.id for x in slots}


def test_fixed_comfy_session_retry_reuses_saved_prompt_plan():
    db=make_db()
    db.add(Profile(id="modelka",name="Modelka",profile_type="ai_creator",description="",tone_prompt="",media_folder=""))
    db.commit()
    session=ContentSession(profile_id="modelka",kind="editorial_cycle",status="PLANNED",goal="test")
    db.add(session);db.flush()
    slot=EditorialSlot(
        session_id=session.id,profile_id="modelka",slot_key="s",status="MEDIA_QUEUED",
        scheduled_for=datetime(2026,11,2,18,0),theme="theme",lane="experiment",
        format="photo",platform="instagram",objective="reach",rationale="test",
        media_query="theme",creative_brief_json="{}",research_refs_json="[]"
    )
    db.add(slot);db.flush()
    plan={"session_title":"x","slots":[{"slot_id":slot.id,"items":[{"key":"1","positive":"x","negative":"","seed_hint":1,"notes":""}],"global_negative":""}]}
    job=PipelineJob(
        session_id=session.id,profile_id="modelka",job_key="media-ai-session-001",
        job_type="MEDIA_SELECT_OR_GENERATE",status="RUNNING",priority=40,
        payload_json=json.dumps({"mode":"fixed_comfy_session","slot_ids":[slot.id]}),
        result_json=json.dumps({"mode":"fixed_comfy_session","prompt_plan":plan,"slot_batches":[]})
    )
    db.add(job);db.commit()
    with patch("app.services.media_worker.prompt_agent.build_session_prompt_batch") as planner, \
         patch("app.services.media_worker.lmstudio_manager.unload_managed",return_value={"enabled":False}), \
         patch("app.services.media_worker.comfy_workflow.queue_batch",return_value=[{"prompt_id":"p"}]):
        result=media_worker.execute_media_job(db,job)
    planner.assert_not_called()
    assert result["slot_count"]==1
