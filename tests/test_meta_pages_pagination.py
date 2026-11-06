"""Facebook Page enumeration never truncates after the first Graph page."""
from unittest.mock import patch
from app.providers.meta_facebook import MetaFacebookProvider


def test_pages_follow_cursor_and_deduplicate_ids():
    provider = MetaFacebookProvider()
    first = {"data": [{"id": str(i), "name": f"Page {i}", "access_token": "page-token"} for i in range(100)],
             "paging": {"cursors": {"after": "cursor-100"}, "next": "https://graph.facebook.com/opaque"}}
    second = {"data": [{"id": "99", "name": "Repeated"}, {"id": "100", "name": "Page 100"}],
              "paging": {}}
    def reply(payload):
        class Response:
            is_success = True
            def json(self): return payload
        return Response()
    with patch("app.providers.meta_facebook.provider_secret_store.get", return_value={"user_access_token": "USER_SECRET"}), \
         patch("app.providers.meta_facebook.httpx.get", side_effect=[reply(first), reply(second)]) as get:
        pages = provider._pages("local-secret://provider/100")
    assert len(pages) == 101
    assert len({page["id"] for page in pages}) == 101
    assert get.call_count == 2
    assert get.call_args_list[0].kwargs["params"].get("after") is None
    assert get.call_args_list[1].kwargs["params"]["after"] == "cursor-100"
    assert all(call.args[0].endswith("/me/accounts") for call in get.call_args_list)


def test_last_page_cursor_without_next_does_not_trigger_another_fetch():
    provider = MetaFacebookProvider()
    class Response:
        is_success = True
        def json(self):
            return {"data": [{"id": "last", "name": "Last"}], "paging": {"cursors": {"after": "last-cursor"}}}
    with patch("app.providers.meta_facebook.provider_secret_store.get", return_value={"user_access_token": "x"}), \
         patch("app.providers.meta_facebook.httpx.get", return_value=Response()) as get:
        assert len(provider._pages("ref")) == 1
    get.assert_called_once()
