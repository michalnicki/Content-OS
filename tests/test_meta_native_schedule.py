"""Meta-native scheduling creates an unpublished Page feed post and verifies it."""
from unittest.mock import patch, call

import pytest

from app.services import meta_api


def test_text_scheduling_uses_published_false_and_reads_back_time():
    epoch = 1800000000
    with patch("app.services.meta_api._publish_cfg", return_value={
        "page_id": "selected_page", "access_token": "SECRET"
    }), patch("app.services.meta_api._request", side_effect=[
        {"id": "selected_page_post1"},
        {"id": "selected_page_post1", "is_published": False, "scheduled_publish_time": epoch}
    ]) as request:
        result = meta_api.schedule_facebook_page_post("Pasta", epoch, profile_id="cooking")
    assert result["remote_post_id"] == "selected_page_post1"
    assert result["scheduled_epoch"] == epoch
    assert request.call_count == 2
    args, kwargs = request.call_args_list[0]
    assert args == ("POST", "selected_page/feed")
    assert kwargs["profile_id"] == "cooking"
    assert kwargs["publish"] is True
    assert kwargs["params"]["published"] == "false"
    assert kwargs["params"]["scheduled_publish_time"] == str(epoch)
    assert kwargs["params"]["message"] == "Pasta"


def test_photo_schedule_first_uploads_unpublished_media_then_schedules_feed():
    epoch=1800000000
    with patch("app.services.meta_api._publish_cfg", return_value={"page_id": "page"}), \
         patch("app.services.meta_api._request", side_effect=[
             {"id": "photo123"},
             {"id": "page_post123"},
             {"id": "page_post123", "is_published": False, "scheduled_publish_time": epoch},
         ]) as request:
        result=meta_api.schedule_facebook_page_post(
            "Pasta", epoch, profile_id="cooking", image_url="https://example.test/image.jpg"
        )
    assert result["remote_post_id"] == "page_post123"
    assert request.call_args_list[0].args == ("POST", "page/photos")
    assert request.call_args_list[0].kwargs["params"]["published"] == "false"
    assert request.call_args_list[1].args == ("POST", "page/feed")
    assert "photo123" in request.call_args_list[1].kwargs["params"]["attached_media"]
    assert request.call_args_list[1].kwargs["params"]["published"] == "false"


def test_meta_does_not_claim_scheduled_without_readback_confirmation():
    with patch("app.services.meta_api._publish_cfg", return_value={"page_id": "page"}), \
         patch("app.services.meta_api._request", side_effect=[
             {"id": "page_post"},
             {"id": "page_post", "is_published": True, "scheduled_publish_time": 1800000000}
         ]):
        with pytest.raises(RuntimeError, match="potwierdzić"):
            meta_api.schedule_facebook_page_post("Pasta", 1800000000, profile_id="cooking")


def test_remote_reschedule_requires_readback():
    with patch("app.services.meta_api._request", side_effect=[
        {"success": True},
        {"id": "post", "is_published": False, "scheduled_publish_time": 1800000020}
    ]):
        with pytest.raises(RuntimeError, match="potwierdziło"):
            meta_api.update_facebook_page_schedule("cooking", "post", 1800000000-1000)


def test_schedule_route_is_idempotent_and_marks_remote_meta_only_after_confirmation():
    from datetime import timedelta
    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from app.database import SessionLocal
    from app.main import app
    from app.models import Post, ProfilePolicy, PublicationAttempt
    from app.services.time_utils import local_now

    post_id = None
    original_policy = None
    try:
        with SessionLocal() as db:
            policy = db.get(ProfilePolicy, "michal")
            if policy:
                original_policy = policy.publishing_enabled
                policy.publishing_enabled = True
                db.commit()
        with TestClient(app) as client:
            # Lifespan may seed a policy; enable after application startup.
            with SessionLocal() as db:
                policy = db.get(ProfilePolicy, "michal")
                original_policy = policy.publishing_enabled
                policy.publishing_enabled = True
                db.commit()
            at = (local_now() + timedelta(days=1)).replace(second=0, microsecond=0)
            response = client.post("/api/posts", json={
                "profile_id": "michal", "title": "Planner smoke",
                "caption": "Test bez wysyłki", "format": "text",
                "platforms": ["facebook"], "publish_at": at.isoformat(),
            })
            assert response.status_code == 200, response.text
            post_id = response.json()["id"]
            with patch("app.services.meta_scheduling.meta_api.schedule_facebook_page_post",
                       return_value={"remote_post_id":"page_post1","scheduled_epoch":1800000000,
                                     "page_id":"page"}) as publish:
                scheduled=client.post(f"/api/posts/{post_id}/facebook/schedule")
                repeated=client.post(f"/api/posts/{post_id}/facebook/schedule")
            assert scheduled.status_code == 200, scheduled.text
            assert scheduled.json()["meta_scheduled"] is True
            assert repeated.status_code == 409
            publish.assert_called_once()
            detail=client.get(f"/api/posts/{post_id}")
            assert detail.json()["meta_scheduled"] is True
            with SessionLocal() as db:
                attempts=db.scalars(select(PublicationAttempt).where(
                    PublicationAttempt.post_id==post_id)).all()
                assert len(attempts)==1
                assert attempts[0].status=="REMOTE_SCHEDULED"
    finally:
        with SessionLocal() as db:
            if post_id:
                for attempt in db.scalars(select(PublicationAttempt).where(
                    PublicationAttempt.post_id==post_id)).all():
                    db.delete(attempt)
                post=db.get(Post,post_id)
                if post:db.delete(post)
            policy=db.get(ProfilePolicy,"michal")
            if policy is not None and original_policy is not None:
                policy.publishing_enabled=original_policy
            db.commit()


def test_meta_schedule_ambiguity_never_auto_retries():
    from datetime import timedelta
    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from app.database import SessionLocal
    from app.main import app
    from app.models import Post, ProfilePolicy, PublicationAttempt
    from app.services.time_utils import local_now

    post_id=None
    previous=None
    try:
        with TestClient(app) as client:
            with SessionLocal() as db:
                policy=db.get(ProfilePolicy,"michal")
                previous=policy.publishing_enabled
                policy.publishing_enabled=True
                db.commit()
            at=(local_now()+timedelta(days=2)).replace(second=0,microsecond=0)
            created=client.post("/api/posts",json={"profile_id":"michal","title":"Ambiguous",
                "caption":"Test no remote","format":"text","platforms":["facebook"],
                "publish_at":at.isoformat()})
            assert created.status_code==200,created.text
            post_id=created.json()["id"]
            with patch("app.services.meta_scheduling.meta_api.schedule_facebook_page_post",
                       side_effect=RuntimeError("network ambiguous")) as remote:
                first=client.post(f"/api/posts/{post_id}/facebook/schedule")
                second=client.post(f"/api/posts/{post_id}/facebook/schedule")
            assert first.status_code==502
            assert second.status_code==409
            remote.assert_called_once()
            with SessionLocal() as db:
                post=db.get(Post,post_id)
                assert post.status=="PUBLISH_UNKNOWN"
                attempt=db.scalar(select(PublicationAttempt).where(
                    PublicationAttempt.post_id==post_id))
                assert attempt.status=="UNKNOWN"
    finally:
        with SessionLocal() as db:
            if post_id:
                for attempt in db.scalars(select(PublicationAttempt).where(
                    PublicationAttempt.post_id==post_id)).all():
                    db.delete(attempt)
                row=db.get(Post,post_id)
                if row:db.delete(row)
            policy=db.get(ProfilePolicy,"michal")
            if policy is not None and previous is not None:
                policy.publishing_enabled=previous
            db.commit()
