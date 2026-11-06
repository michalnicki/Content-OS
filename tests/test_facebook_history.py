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
