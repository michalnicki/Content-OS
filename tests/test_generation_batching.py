import json
from datetime import datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ContentSession, EditorialSlot, PipelineJob, Profile, ProfilePolicy
from app.services import media_bridge


def make_db():
    engine=create_engine("sqlite+pysqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,future=True)
    return Session()


def test_ai_creator_queues_one_session_generation_job_for_all_slots():
    db=make_db()
    db.add(Profile(
        id="modelka",name="Modelka AI",profile_type="ai_creator",
        description="AI creator",tone_prompt="",media_folder=""
    ))
    db.add(ProfilePolicy(
        profile_id="modelka",
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel"]),
        generation_mode="fixed_comfy_workflow",
        region="PL",language="pl",timezone="Europe/Warsaw",
        autonomy_enabled=True,analytics_enabled=True,publishing_enabled=False,daily_post_cap=3
    ))
    db.commit()

    session=ContentSession(profile_id="modelka",kind="editorial_cycle",status="PLANNED",goal="test")
    db.add(session);db.flush()
    for i in range(6):
        db.add(EditorialSlot(
            session_id=session.id,profile_id="modelka",slot_key=f"slot-{i}",
            status="PLANNED",scheduled_for=datetime(2026,11,1)+timedelta(days=i),
            theme=f"theme {i}",lane="experiment",format="carousel" if i%2 else "photo",
            platform="instagram",objective="reach",rationale="test",
            media_query=f"theme {i}",creative_brief_json="{}",research_refs_json="[]"
        ))
    db.commit()

    result=media_bridge.enqueue_slot_media_jobs(db,session)
    jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session.id)).all()

    assert result["mode"]=="fixed_comfy_session"
    assert result["generation_sessions"]>=2
    assert result["created"]==len(jobs)
    all_slot_ids=[]
    for job in jobs:
        payload=json.loads(job.payload_json)
        assert payload["mode"]=="fixed_comfy_session"
        assert payload["one_llm_call_for_session"] is True
        assert payload["candidate_budget"]<=result["prompt_budget"]
        assert len(payload["slot_ids"])>=1
        all_slot_ids.extend(payload["slot_ids"])
    assert len(all_slot_ids)==6
    assert len(set(all_slot_ids))==6

    slots=db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id)).all()
    assert {x.status for x in slots}=={"MEDIA_QUEUED"}


def test_existing_media_profile_still_queues_per_slot_selection_jobs():
    db=make_db()
    db.add(Profile(
        id="michal",name="Michał",profile_type="personal_brand",
        description="photo video",tone_prompt="",media_folder=""
    ))
    db.add(ProfilePolicy(
        profile_id="michal",
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel","reel"]),
        generation_mode="existing_media",
        region="PL",language="pl",timezone="Europe/Warsaw",
        autonomy_enabled=True,analytics_enabled=True,publishing_enabled=False,daily_post_cap=3
    ))
    db.commit()

    session=ContentSession(profile_id="michal",kind="editorial_cycle",status="PLANNED",goal="test")
    db.add(session);db.flush()
    for i in range(3):
        db.add(EditorialSlot(
            session_id=session.id,profile_id="michal",slot_key=f"slot-{i}",
            status="PLANNED",scheduled_for=datetime(2026,11,1)+timedelta(days=i),
            theme="wedding",lane="proven",format="photo",platform="instagram",
            objective="reach",rationale="test",media_query="wedding",
            creative_brief_json="{}",research_refs_json="[]"
        ))
    db.commit()

    result=media_bridge.enqueue_slot_media_jobs(db,session)
    jobs=db.scalars(select(PipelineJob).where(PipelineJob.session_id==session.id)).all()

    assert result["created"]==3
    assert result["mode"]=="existing_media"
    assert len(jobs)==3
    assert all(json.loads(x.payload_json)["mode"]=="existing_media" for x in jobs)
