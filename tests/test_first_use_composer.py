"""First-use manual Facebook posting contract. No external write is performed."""
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Post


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
            assert "zatwierdzony" in publish.text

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
