"""First-use manual Facebook posting contract. No external write is performed."""
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Asset, Post


def test_manual_text_post_is_saved_for_review_and_not_auto_published():
    created_id = None
    try:
        with TestClient(app) as client:
            response = client.post("/api/posts", json={
                "profile_id": "michal",
                "title": "Pierwszy post",
                "format": "text",
                "caption": "Testowa treść do sprawdzenia",
                "platforms": ["facebook"],
                "asset_ids": [],
            })
            assert response.status_code == 200, response.text
            post = response.json()
            created_id = post["id"]
            assert post["status"] == "WAITING_FOR_HUMAN"
            assert post["platforms"] == ["facebook"]
            assert post["assets"] == []

            # The direct publishing endpoint must not send unapproved content.
            publish = client.post(f"/api/posts/{created_id}/publish")
            assert publish.status_code == 409
            assert "Publikacja wymaga APPROVED" in publish.text

            # The post is still available as a draft in the selected profile.
            listed = client.get("/api/posts?profile_id=michal")
            assert listed.status_code == 200
            assert created_id in {item["id"] for item in listed.json()}
    finally:
        if created_id is not None:
            with SessionLocal() as db:
                created = db.scalar(select(Post).where(Post.id == created_id))
                if created:
                    db.delete(created)
                    db.commit()


def test_fresh_post_detail_and_status_conflict_prevent_unsafe_publish():
    created_id = None
    try:
        with TestClient(app) as client:
            created = client.post("/api/posts", json={
                "profile_id": "michal",
                "title": "Review status check",
                "format": "text",
                "caption": "Bez publikacji na Facebooku",
                "platforms": ["facebook"],
                "asset_ids": [],
            })
            assert created.status_code == 200, created.text
            created_id = created.json()["id"]
            detail = client.get(f"/api/posts/{created_id}")
            assert detail.status_code == 200
            assert detail.json()["status"] == "WAITING_FOR_HUMAN"

            # Simulate a stale browser card that still displays APPROVED while
            # the server knows the post returned to WAITING_FOR_HUMAN.
            approved = client.patch(
                f"/api/posts/{created_id}/status", json={"status": "APPROVED"}
            )
            assert approved.status_code == 200
            changed = client.patch(
                f"/api/posts/{created_id}/status",
                json={"status": "WAITING_FOR_HUMAN"},
            )
            assert changed.status_code == 200

            fresh = client.get(f"/api/posts/{created_id}")
            assert fresh.json()["status"] == "WAITING_FOR_HUMAN"
            publish = client.post(f"/api/posts/{created_id}/publish")
            assert publish.status_code == 409
            assert f"Post #{created_id}" in publish.text
            assert "WAITING_FOR_HUMAN" in publish.text
            assert "APPROVED" in publish.text
    finally:
        if created_id is not None:
            with SessionLocal() as db:
                created = db.scalar(select(Post).where(Post.id == created_id))
                if created:
                    db.delete(created)
                    db.commit()


def test_photo_post_can_be_created_with_empty_caption():
    created_id = asset_id = None
    try:
        with SessionLocal() as db:
            asset = Asset(
                profile_id="michal", path="storage/test-captionless-photo.jpg",
                filename="test-captionless-photo.jpg", content_hash="captionless-photo-test",
                media_type="image",
            )
            db.add(asset); db.commit(); db.refresh(asset)
            asset_id = asset.id
        with TestClient(app) as client:
            response = client.post("/api/posts", json={
                "profile_id": "michal",
                "title": "Zdjęcie bez copy",
                "format": "photo",
                "caption": "",
                "platforms": ["facebook"],
                "asset_ids": [asset_id],
            })
            assert response.status_code == 200, response.text
            created_id = response.json()["id"]
            assert response.json()["caption"] == ""
            assert [x["id"] for x in response.json()["assets"]] == [asset_id]
    finally:
        with SessionLocal() as db:
            if created_id:
                row = db.get(Post, created_id)
                if row: db.delete(row)
                db.commit()
            if asset_id:
                asset = db.get(Asset, asset_id)
                if asset: db.delete(asset)
                db.commit()
