from unittest.mock import patch

import pytest

from app.services import meta_api


def test_publish_does_not_fallback_to_legacy_or_env_target(monkeypatch):
    monkeypatch.setenv("META_ACCESS_TOKEN", "legacy-token")
    monkeypatch.setenv("META_PAGE_ID", "legacy-page")
    with patch("app.services.meta_api.provider_connection_account", return_value={}):
        with pytest.raises(RuntimeError, match="ProviderConnection"):
            meta_api.publish_facebook_text("test", profile_id="brand")


def test_publish_uses_only_selected_publish_capable_provider_connection():
    runtime = {
        "access_token": "page-token",
        "page_id": "selected-page",
        "ig_user_id": "",
        "source": "provider_connection",
    }
    with patch("app.services.meta_api.provider_connection_account", return_value=runtime) as account, \
         patch("app.services.meta_api.httpx.request") as request:
        request.return_value.is_success = True
        request.return_value.json.return_value = {"id": "selected-page_123"}
        result = meta_api.publish_facebook_text("safe target", profile_id="brand")

    assert account.call_count >= 1
    assert all(
        call.args == ("brand", "meta") and call.kwargs == {"required_capability": "publish"}
        for call in account.call_args_list
    )
    assert result["id"] == "selected-page_123"
    args, kwargs = request.call_args
    assert "/selected-page/feed" in args[1]
    assert kwargs["params"]["access_token"] == "page-token"


def test_photo_publish_requires_explicitly_selected_provider_page(monkeypatch):
    monkeypatch.setenv("META_ACCESS_TOKEN", "legacy-token")
    monkeypatch.setenv("META_PAGE_ID", "legacy-page")
    with patch("app.services.meta_api.provider_connection_account", return_value={}):
        with pytest.raises(RuntimeError, match="ProviderConnection"):
            meta_api.publish_facebook_photo("https://example.com/photo.jpg", profile_id="brand")


def test_photo_publish_uses_selected_provider_page():
    runtime = {
        "access_token": "page-token",
        "page_id": "selected-page",
        "ig_user_id": "",
        "source": "provider_connection",
    }
    with patch("app.services.meta_api.provider_connection_account", return_value=runtime) as account, \
         patch("app.services.meta_api.httpx.request") as request:
        request.return_value.is_success = True
        request.return_value.json.return_value = {"id": "selected-page_456"}
        result = meta_api.publish_facebook_photo(
            "https://example.com/photo.jpg", caption="selected target", profile_id="brand"
        )

    assert result["id"] == "selected-page_456"
    assert all(
        call.args == ("brand", "meta") and call.kwargs == {"required_capability": "publish"}
        for call in account.call_args_list
    )
    args, kwargs = request.call_args
    assert "/selected-page/photos" in args[1]
    assert kwargs["params"]["access_token"] == "page-token"
