import json
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Asset, Post, PostAsset, Profile, ProfilePolicy, PublicationAttempt
from app.services import publication_service, scheduler
from app.services.time_utils import local_now


def make_db():
    engine=create_engine("sqlite+pysqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,future=True)
    return Session()


def setup_due_post(db):
    db.add(Profile(id="test",name="Test",profile_type="brand",description="",tone_prompt="",media_folder=""))
    db.add(ProfilePolicy(
        profile_id="test",primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo"]),generation_mode="existing_media",
        region="PL",language="pl",timezone="Europe/Warsaw",
        autonomy_enabled=False,analytics_enabled=True,publishing_enabled=True,daily_post_cap=3
    ))
    db.commit()
    asset=Asset(
        profile_id="test",source="local_folder",path="/tmp/a.jpg",filename="a.jpg",
        media_type="image",content_hash="a"*64,status="AI_REVIEWED",tags="{}"
    )
    db.add(asset);db.flush()
    post=Post(
        profile_id="test",title="Test",format="photo",category="test",caption="caption",
        platforms=json.dumps(["instagram"]),status="SCHEDULED",
        publish_at=local_now("Europe/Warsaw")-timedelta(minutes=1)
    )
    db.add(post);db.flush()
    db.add(PostAsset(post_id=post.id,asset_id=asset.id,position=0))
    db.commit()
    return post


def test_remote_timeout_is_not_automatically_retried():
    db=make_db()
    post=setup_due_post(db)

    with patch("app.services.publication_service.publisher.prepare_media_urls",return_value=["https://cdn.test/a.jpg"]), \
         patch("app.services.publication_service.publisher.publish_prepared",side_effect=TimeoutError("response lost")) as remote:
        first=scheduler.run_due_once(db,10)
        assert len(first["unknown"])==1
        assert remote.call_count==1

    db.refresh(post)
    assert post.status=="PUBLISH_UNKNOWN"
    attempt=db.scalar(select(PublicationAttempt).where(PublicationAttempt.post_id==post.id))
    assert attempt.status=="UNKNOWN"

    with patch("app.services.publication_service.publisher.publish_prepared") as remote_again:
        second=scheduler.run_due_once(db,10)
        remote_again.assert_not_called()
        assert second["checked"]==0

    publication_service.resolve_unknown(db,attempt.id,"retry")
    db.refresh(post)
    assert post.status=="SCHEDULED"

    with patch("app.services.publication_service.publisher.publish_prepared",return_value={"platform":"instagram","result":{"id":"remote"}}) as remote_retry:
        third=scheduler.run_due_once(db,10)
        remote_retry.assert_called_once()
        assert len(third["published"])==1
    db.refresh(post)
    assert post.status=="PUBLISHED"
