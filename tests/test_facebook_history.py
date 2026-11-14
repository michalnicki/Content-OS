"""History backfill is read-only, resumable by cursor and idempotent."""
from datetime import datetime
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import PerformanceSnapshot
from app.services import facebook_history, calendar_service, analytics_service


def test_facebook_history_cursor_batches_upsert_and_feed_calendar():
    engine=create_engine("sqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)
    first={"data":[
        {"id":"page_1", "message":"Zima w Alpach", "created_time":"2025-01-15T12:00:00+0000",
         "reactions":{"summary":{"total_count":8}},
         "comments":{"summary":{"total_count":3}}},
    ], "paging":{"next":"https://graph.facebook.com/opaque", "cursors":{"after":"NEXT"}}}
    second={"data":[
        {"id":"page_1", "message":"Zima w Alpach - edycja", "created_time":"2025-01-15T12:00:00+0000",
         "reactions":{"summary":{"total_count":12}}},
        {"id":"page_2", "message":"Drugi post", "created_time":"2025-01-20T12:00:00+0000"}
    ],"paging":{}}
    class Response:
        is_success=True
        status_code=200
        def __init__(self,payload):self.payload=payload
        def json(self):return self.payload
    try:
        with Session() as db, patch("app.services.facebook_history.provider_connection_account",
             return_value={"page_id":"PAGE", "access_token":"PAGE_SECRET"}) as connection, \
             patch("app.services.facebook_history.httpx.get",
             side_effect=[Response(first),Response(second)]) as get:
            a=facebook_history.sync_page(db,"test",limit=100)
            b=facebook_history.sync_page(db,"test",after=a["next_cursor"])
            assert a["next_cursor"]=="NEXT" and a["created"]==1
            assert b["created"]==1 and b["updated"]==1 and not b["has_more"]
            assert get.call_args_list[1].kwargs["params"]["after"]=="NEXT"
            assert get.call_args_list[0].args[0].endswith("/PAGE/posts")
            connection.assert_called_with("test","meta",required_capability="analytics")
            rows=db.scalars(select(PerformanceSnapshot)).all()
            assert len(rows)==2
            assert next(x for x in rows if x.external_content_id=="page_1").likes==12
            assert next(x for x in rows if x.external_content_id=="page_2").likes is None
            assert "PAGE_SECRET" not in rows[0].raw_json
            cal=calendar_service.build_calendar(db,"test","2025-01-01")
            history=[x for x in cal["items"] if x["kind"]=="facebook_history"]
            assert len(history)==2
            assert all(x["platform"]=="facebook" for x in history)
            report=analytics_service.build_analytics(db,"test",36500)
            assert report["kpis"]["measured_posts"]==2
    finally:
        engine.dispose()


def test_facebook_history_rejects_absent_selected_analytics_connection():
    from pytest import raises
    with patch("app.services.facebook_history.provider_connection_account",return_value={}):
        with raises(ValueError,match="analityki"):
            facebook_history._selected_page("test")


def test_facebook_history_retries_basic_fields_after_graph_400():
    engine=create_engine("sqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)

    class Response:
        def __init__(self,status,payload):
            self.status_code=status
            self.is_success=200 <= status < 300
            self.payload=payload
        def json(self):return self.payload

    rejected=Response(400,{"error":{"message":"Unsupported field full_picture","code":100}})
    ok=Response(200,{"data":[
        {"id":"page_3","message":"Fallback działa","created_time":"2025-02-01T12:00:00+0000"}
    ],"paging":{}})

    try:
        with Session() as db, patch("app.services.facebook_history.provider_connection_account",
             return_value={"page_id":"PAGE", "access_token":"PAGE_SECRET"}),              patch("app.services.facebook_history.httpx.get",side_effect=[rejected,ok]) as get:
            result=facebook_history.sync_page(db,"test")
            assert result["created"]==1
            assert result["degraded_fields"] is True
            assert get.call_count==2
            assert get.call_args_list[0].kwargs["params"]["fields"]==facebook_history.POST_FIELDS
            assert get.call_args_list[1].kwargs["params"]["fields"]==facebook_history.BASIC_POST_FIELDS
            row=db.scalar(select(PerformanceSnapshot).where(
                PerformanceSnapshot.external_content_id=="page_3"))
            assert row is not None
            assert row.likes is None and row.comments is None and row.shares is None
    finally:
        engine.dispose()


def test_facebook_history_exposes_safe_graph_error_without_token():
    engine=create_engine("sqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)

    class Response:
        status_code=400
        is_success=False
        def json(self):
            return {"error":{"message":"Invalid OAuth access token PAGE_SECRET","code":190}}

    try:
        with Session() as db, patch("app.services.facebook_history.provider_connection_account",
             return_value={"page_id":"PAGE", "access_token":"PAGE_SECRET"}),              patch("app.services.facebook_history.httpx.get",side_effect=[Response(),Response()]):
            from pytest import raises
            with raises(RuntimeError) as exc:
                facebook_history.sync_page(db,"test")
            message=str(exc.value)
            assert "Invalid OAuth access token" in message
            assert "code 190" in message
            assert "PAGE_SECRET" not in message
    finally:
        engine.dispose()


def test_analytics_content_ranking_uses_latest_measured_snapshots_and_keeps_missing_metrics():
    from datetime import timedelta
    from app.models import Post, Profile, Workspace

    engine=create_engine("sqlite:///:memory:",future=True)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)
    now=datetime.utcnow()
    try:
        with Session() as db:
            db.add(Workspace(id="analytics_workspace",name="Analytics",slug="analytics-tests"))
            db.flush()
            db.add(Profile(id="analytics_profile",workspace_id="analytics_workspace",name="Profile A"))
            db.add(Profile(id="another_profile",workspace_id="analytics_workspace",name="Profile B"))
            db.flush()
            post=Post(profile_id="analytics_profile",title="Best reel",format="reel",status="PUBLISHED")
            db.add(post)
            db.flush()
            db.add_all([
                PerformanceSnapshot(
                    profile_id="analytics_profile",platform="facebook",external_content_id="one",
                    post_id=post.id,format="reel",theme="Topic",published_at=now-timedelta(days=2),
                    captured_at=now-timedelta(hours=3),views=60,reach=40,likes=2
                ),
                PerformanceSnapshot(
                    profile_id="analytics_profile",platform="facebook",external_content_id="one",
                    post_id=post.id,format="reel",theme="Topic",published_at=now-timedelta(days=2),
                    captured_at=now-timedelta(hours=1),views=120,reach=None,likes=7
                ),
                PerformanceSnapshot(
                    profile_id="analytics_profile",platform="instagram",external_content_id="two",
                    format="photo",theme="Unlinked post",published_at=now-timedelta(days=1),
                    captured_at=now,views=None,reach=80,likes=None
                ),
                PerformanceSnapshot(
                    profile_id="another_profile",platform="facebook",external_content_id="foreign",
                    format="photo",published_at=now-timedelta(days=1),
                    captured_at=now,views=9000
                ),
            ])
            db.commit()
            data=analytics_service.build_analytics(db,"analytics_profile",days=90)
            rows=data["top_content"]
            assert len(rows)==2
            assert rows[0]["title"]=="Best reel" and rows[0]["post_id"]==post.id
            assert rows[0]["metrics"]["views"]==120
            assert rows[0]["metrics"]["reach"] is None
            assert rows[1]["post_id"] is None
            assert rows[1]["metrics"]["views"] is None
            assert rows[1]["metrics"]["reach"]==80
            assert data["kpis"]["measured_posts"]==2
            assert all(row["metrics"]["views"]!=9000 for row in rows)
    finally:
        engine.dispose()
