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
