import json
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    Asset, ContentSession, EditorialSlot, Post, Profile, SlotAsset
)
from app.services import (
    media_intelligence, profile_policy, quality_orchestrator, review_service, scheduler
)
from app.services.time_utils import local_now


def make_db():
    engine=create_engine("sqlite+pysqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,future=True)
    return Session()


def add_asset(db,profile_id,idx,subject,tags,score):
    asset=Asset(
        profile_id=profile_id,
        source="local_folder",
        path=f"/tmp/nonexistent-{idx}.jpg",
        filename=f"{idx}.jpg",
        media_type="image",
        content_hash=(str(idx)*64)[:64],
        ai_score=score,
        status="AI_REVIEWED",
        tags=json.dumps({
            "quality_version":1,
            "vision":{
                "subject":subject,
                "tags":tags,
                "issues":[],
                "suggested_formats":["photo","carousel"],
                "composition_score":score,
                "aesthetic_score":score,
                "publishability_score":score,
            }
        }),
    )
    db.add(asset);db.flush()
    return asset


def test_media_to_review_to_schedule_and_permissioned_publish():
    db=make_db()
    profile=Profile(
        id="test",name="Test",profile_type="personal_brand",
        description="Wedding and portrait photography",tone_prompt="natural",media_folder=""
    )
    db.add(profile);db.commit()
    policy=profile_policy.ensure(db,"test")
    policy.allowed_formats_json=json.dumps(["photo","carousel"])
    policy.generation_mode="existing_media"
    policy.autonomy_enabled=True
    policy.publishing_enabled=False
    db.commit()

    assets=[
        add_asset(db,"test",1,"wedding couple outdoors",["wedding","couple","outdoor"],92),
        add_asset(db,"test",2,"bride and groom portrait",["wedding","bride","groom"],89),
        add_asset(db,"test",3,"wedding details",["wedding","details","rings"],86),
        add_asset(db,"test",4,"car on a road",["automotive","car"],95),
    ]
    db.commit()

    session=ContentSession(profile_id="test",kind="editorial_cycle",status="PLANNED",goal="test")
    db.add(session);db.flush()
    slot=EditorialSlot(
        session_id=session.id,profile_id="test",slot_key="test-001",status="PLANNED",
        scheduled_for=local_now("Europe/Warsaw")-timedelta(minutes=1),
        theme="wedding",lane="proven",format="photo",platform="instagram",
        objective="reach",rationale="test",media_query="wedding couple",
        creative_brief_json="{}",research_refs_json="[]",strategy_score=1.0,
    )
    db.add(slot);db.commit()

    ranked=media_intelligence.rank_assets(db,slot)
    assert ranked[0]["asset_id"] in {assets[0].id,assets[1].id,assets[2].id}
    assert ranked[0]["asset_id"] != assets[3].id

    for rank,item in enumerate(ranked[:3],start=1):
        db.add(SlotAsset(
            slot_id=slot.id,asset_id=item["asset_id"],profile_id="test",
            origin="library",status="CANDIDATE",
            relevance_score=item["relevance"],quality_score=item["quality_score"],
            final_score=item["score"],rank=rank,detail_json=json.dumps(item),
        ))
    db.commit()

    qa=quality_orchestrator.build_review_candidates(db,slot,profile.description)
    assert qa["options"] >= 1
    groups=review_service.list_review_groups(db,"test")
    # Copy Agent normally moves COPY_PENDING -> READY. Emulate completed copy here.
    from app.models import ReviewOption
    option=db.scalar(select(ReviewOption).where(ReviewOption.slot_id==slot.id).order_by(ReviewOption.option_no))
    assert option is not None
    option.caption="Test caption"
    option.status="READY"
    slot.status="WAITING_FOR_HUMAN"
    db.commit()

    groups=review_service.list_review_groups(db,"test")
    assert len(groups)==1
    approved=review_service.approve_option(db,option.id)
    assert approved["status"]=="SCHEDULED"
    post=db.get(Post,approved["post_id"])
    assert post.status=="SCHEDULED"

    # Global scheduler must not bypass per-profile publishing permission.
    with patch("app.services.publication_service.publisher.prepare_media_urls") as stage, \
         patch("app.services.publication_service.publisher.publish_prepared") as remote:
        result=scheduler.run_due_once(db,10)
        stage.assert_not_called()
        remote.assert_not_called()
        assert result["published"]==[]

    assert post.publish_at>local_now("Europe/Warsaw")  # Slice D replaces expired proposal timing.
    # Make the internally scheduled post due to test the downstream publisher separately.
    post.publish_at=local_now("Europe/Warsaw")-timedelta(minutes=1)
    policy.publishing_enabled=True
    db.commit()
    with patch("app.services.publication_service.publisher.prepare_media_urls",return_value=["https://cdn.test/1.jpg"]) as stage, \
         patch("app.services.publication_service.publisher.publish_prepared",return_value={"platform":"instagram","result":{"id":"remote-1"}}) as remote:
        result=scheduler.run_due_once(db,10)
        stage.assert_called_once()
        remote.assert_called_once()
        assert len(result["published"])==1
        db.refresh(post)
        assert post.status=="PUBLISHED"
