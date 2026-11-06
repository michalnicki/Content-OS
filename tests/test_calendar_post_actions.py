"""Safe scheduled post actions: explicit publish, reschedule and cancellation, no real Meta writes."""
from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Post, PublicationAttempt
from app.services.time_utils import local_now


def make_post(client):
    response = client.post("/api/posts", json={
        "profile_id": "michal", "title": "Planowany test",
        "format": "text", "caption": "Zawartość testowa",
        "platforms": ["facebook"], "asset_ids": [],
    })
    assert response.status_code == 200, response.text
    return response.json()["id"]


def clean_post(post_id):
    with SessionLocal() as db:
        for attempt in db.scalars(select(PublicationAttempt).where(
            PublicationAttempt.post_id == post_id
        )).all():
            db.delete(attempt)
        post = db.get(Post, post_id)
        if post:
            db.delete(post)
        db.commit()


def test_scheduled_post_can_be_rescheduled_and_cancelled_without_external_write():
    post_id = None
    with TestClient(app) as client:
        try:
            post_id = make_post(client)
            assert client.patch(f"/api/posts/{post_id}/status",
                json={"status": "SCHEDULED"}).status_code == 200
            future = (local_now() + timedelta(days=3)).replace(second=0, microsecond=0).isoformat()
            changed = client.patch(f"/api/posts/{post_id}/reschedule",
                json={"scheduled_for": future})
            assert changed.status_code == 200, changed.text
            assert changed.json()["status"] == "SCHEDULED"
            cancelled = client.post(f"/api/posts/{post_id}/cancel")
            assert cancelled.status_code == 200, cancelled.text
            assert cancelled.json()["status"] == "REJECTED"
            assert client.get(f"/api/posts/{post_id}").json()["publish_at"] is None
            assert client.post(f"/api/posts/{post_id}/publish-now").status_code == 409
        finally:
            if post_id:
                clean_post(post_id)


def test_publish_now_rejects_unknown_or_started_remote_attempt_even_when_scheduled():
    post_id = None
    with TestClient(app) as client:
        try:
            post_id = make_post(client)
            client.patch(f"/api/posts/{post_id}/status", json={"status": "SCHEDULED"})
            with SessionLocal() as db:
                db.add(PublicationAttempt(post_id=post_id, profile_id="michal",
                                          platform="facebook", status="UNKNOWN"))
                db.commit()
            with patch("app.main.publication_service.publish_post") as publisher:
                response = client.post(f"/api/posts/{post_id}/publish-now")
            assert response.status_code == 409
            publisher.assert_not_called()
        finally:
            if post_id:
                clean_post(post_id)


def test_cancel_denies_remote_started_attempt_to_avoid_false_unschedule():
    post_id = None
    with TestClient(app) as client:
        try:
            post_id = make_post(client)
            client.patch(f"/api/posts/{post_id}/status", json={"status": "SCHEDULED"})
            with SessionLocal() as db:
                db.add(PublicationAttempt(post_id=post_id, profile_id="michal",
                                          platform="facebook", status="REMOTE_CALL_STARTED"))
                db.commit()
            response = client.post(f"/api/posts/{post_id}/cancel")
            assert response.status_code == 409
        finally:
            if post_id:
                clean_post(post_id)
