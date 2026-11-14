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
    assert kwargs["params"] == {
        "message": "Pasta",
        "published": "false",
        "scheduled_publish_time": "1800000000",
    }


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
    assert request.call_args_list[0].kwargs["params"] == {
        "url": "https://example.test/image.jpg", "published": "false",
    }
    assert request.call_args_list[1] == call(
        "POST", "page/feed", profile_id="cooking", publish=True,
        params={
            "message": "Pasta",
            "published": "false",
            "scheduled_publish_time": "1800000000",
            "attached_media": '[{"media_fbid": "photo123"}]',
            "unpublished_content_type": "SCHEDULED",
        },
    )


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


@pytest.fixture
def native_client(monkeypatch):
    from fastapi.testclient import TestClient
    from app.database import SessionLocal
    from app.main import app
    from app.models import Post, ProfilePolicy
    from app.services import account_config
    objects = {}
    created_ids = []
    monkeypatch.setattr(account_config, 'provider_connection_account', lambda *a, **k: {
        'connection_id': 91, 'page_id': 'page', 'access_token': 'test-only'})
    def graph(method, path, **kwargs):
        params = kwargs.get('params', {})
        if path == 'page/feed':
            objects['page_post1'] = {'id':'page_post1','is_published':False,
                'scheduled_publish_time':int(params['scheduled_publish_time'])}
            return {'id':'page_post1'}
        if path == 'page/scheduled_posts': return {'data':list(objects.values())}
        return objects[path]
    monkeypatch.setattr(meta_api, '_request', graph)
    with TestClient(app) as client:
        with SessionLocal() as db:
            policy=db.get(ProfilePolicy,'michal'); previous=policy.publishing_enabled
            policy.publishing_enabled=True; db.commit()
        try:
            yield client, created_ids
        finally:
            with SessionLocal() as db:
                for post_id in created_ids:
                    row=db.get(Post,post_id)
                    if row: db.delete(row)
                db.get(ProfilePolicy,'michal').publishing_enabled=previous
                db.commit()


def _native_post(native_client):
    from datetime import timedelta
    from app.services.time_utils import local_now
    client, ids = native_client
    response=client.post('/api/posts',json={'profile_id':'michal','caption':'Test no remote',
        'format':'text','platforms':['facebook'],
        'publish_at':(local_now()+timedelta(days=1)).isoformat()})
    assert response.status_code==200,response.text
    ids.append(response.json()['id'])
    return response.json()['id']


def test_normal_approval_schedules_once_and_blocks_generic_remote_mutation(native_client):
    client, _ = native_client
    post_id=_native_post(native_client)
    # Old convenience schedule route cannot bypass human Review.
    assert client.post(f'/api/posts/{post_id}/facebook/schedule').status_code==409
    scheduled=client.patch(f'/api/posts/{post_id}/status',json={'status':'APPROVED'})
    assert scheduled.status_code==200,scheduled.text
    assert scheduled.json()['meta_scheduled'] is True
    assert scheduled.json()['review_state']=='APPROVED'
    assert scheduled.json()['distributions'][0]['remote_id']=='page_post1'
    assert client.post(f'/api/posts/{post_id}/facebook/schedule').status_code==409
    assert client.patch(f'/api/posts/{post_id}',json={'caption':'unsafe edit'}).status_code==409
    assert client.patch(f'/api/posts/{post_id}/status',json={'status':'REJECTED'}).status_code==409
    assert client.get(f'/api/posts/{post_id}').json()['meta_scheduled'] is True


def test_meta_schedule_ambiguity_never_auto_retries(native_client):
    client, _=native_client
    post_id=_native_post(native_client)
    with patch.object(meta_api,'schedule_facebook_page_post',side_effect=RuntimeError('ambiguous')) as remote:
        first=client.patch(f'/api/posts/{post_id}/status',json={'status':'APPROVED'})
        second=client.post(f'/api/posts/{post_id}/facebook/schedule')
        reset=client.patch(f'/api/posts/{post_id}/status',json={'status':'APPROVED'})
    assert first.status_code==502,first.text
    assert second.status_code==409 and reset.status_code==409
    remote.assert_called_once()
    detail=client.get(f'/api/posts/{post_id}').json()
    assert detail['status']=='PUBLISH_UNKNOWN'
    assert detail['distributions'][0]['state']=='UNKNOWN'


def test_direct_facebook_photo_upload_does_not_require_cloudflare_r2(tmp_path):
    from app.services import publisher
    image = tmp_path / "carbonara.jpg"
    image.write_bytes(b"fake-jpeg-content")
    with patch("app.services.publisher.r2_api.upload") as r2, \
         patch("app.services.publisher.meta_api.publish_facebook_local_photo",
               return_value={"post_id": "selected_page_post99"}) as upload:
        urls = publisher.prepare_media_urls("cooking", "facebook", [str(image)])
        response = publisher.publish_prepared(
            "cooking", "facebook", "photo", "Carbonara", [str(image)], urls
        )
    assert urls == []
    assert response["result"]["post_id"] == "selected_page_post99"
    upload.assert_called_once_with(str(image), "Carbonara", profile_id="cooking")
    r2.assert_not_called()


def test_facebook_photo_is_uploaded_from_file_to_selected_page(tmp_path):
    image = tmp_path / "carbonara.jpg"
    image.write_bytes(b"fake-jpeg-content")
    class Response:
        is_success = True
        def json(self): return {"id": "photo1", "post_id": "page_post1"}
    with patch("app.services.meta_api._publish_cfg", return_value={
             "page_id": "selected_page", "access_token": "SECRET"
         }), patch("app.services.meta_api.httpx.post", return_value=Response()) as post:
        result = meta_api.publish_facebook_local_photo(str(image), "Pasta", profile_id="cooking")
    assert result["post_id"] == "page_post1"
    args, kwargs = post.call_args
    assert args[0].endswith("/selected_page/photos")
    assert kwargs["data"]["published"] == "true"
    assert kwargs["data"]["caption"] == "Pasta"
    assert kwargs["files"]["source"][0] == "carbonara.jpg"


def test_meta_schedule_with_local_photo_creates_feed_post(tmp_path):
    image = tmp_path / "carbonara.jpg"
    image.write_bytes(b"test-jpeg-data")
    epoch = 1800000000
    with patch("app.services.meta_api._publish_cfg", return_value={"page_id": "page"}), \
         patch("app.services.meta_api.upload_facebook_photo_file",
               return_value={"id": "media_local"}) as photo, \
         patch("app.services.meta_api._request", side_effect=[
             {"id": "page_post"},
             {"id": "page_post", "is_published": False, "scheduled_publish_time": epoch},
         ]) as request:
        result = meta_api.schedule_facebook_page_post(
            "Pasta", epoch, profile_id="cooking", image_path=str(image)
        )
    assert result["remote_post_id"] == "page_post"
    photo.assert_called_once_with(str(image), profile_id="cooking", published=False)
    assert request.call_args_list[0] == call(
        "POST", "page/feed", profile_id="cooking", publish=True,
        params={
            "message": "Pasta",
            "published": "false",
            "scheduled_publish_time": "1800000000",
            "attached_media": '[{"media_fbid": "media_local"}]',
            "unpublished_content_type": "SCHEDULED",
        },
    )
