import json
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ContentSession, EditorialSlot, Profile, ProfilePolicy
from app.services import media_bridge


def make_db():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, future=True)
    return Session()


def test_culinary_style_profile_uses_generic_comfy_template_not_library():
    db = make_db()
    db.add(Profile(
        id="food", name="Kulinarny", profile_type="media_brand",
        description="generated food benchmark", media_folder=""
    ))
    db.add(ProfilePolicy(
        profile_id="food",
        primary_platform="",
        allowed_formats_json=json.dumps(["photo", "carousel"]),
        generation_mode="comfy_template",
        generation_template_id="food_social",
        region="PL", language="pl", timezone="Europe/Warsaw",
        operator_timezone="Europe/Warsaw", audience_timezone="Europe/Warsaw",
        autonomy_enabled=False, analytics_enabled=True, publishing_enabled=False,
        daily_post_cap=3,
    ))
    db.commit()

    session = ContentSession(profile_id="food", kind="editorial_cycle", status="PLANNED")
    db.add(session); db.flush()
    slot = EditorialSlot(
        session_id=session.id, profile_id="food", slot_key="food-1", status="PLANNED",
        scheduled_for=datetime.now(), theme="pasta", format="photo",
        platform="unassigned", objective="reach", creative_brief_json="{}",
    )
    db.add(slot); db.commit()

    payload = media_bridge.media_job_payload(db, slot)
    assert payload["mode"] == "comfy_template"
    assert payload["template_id"] == "food_social"

    queued = media_bridge.enqueue_slot_media_jobs(db, session)
    assert queued["mode"] == "comfy_template"
    job = db.get(__import__("app.models", fromlist=["PipelineJob"]).PipelineJob, queued["job_ids"][0])
    stored = json.loads(job.payload_json)
    assert stored["mode"] == "comfy_template"
    assert stored["template_id"] == "food_social"
