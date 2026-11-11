from unittest.mock import Mock, patch

import httpx

from app.services import lmstudio_chat


def test_retries_without_reasoning_when_model_rejects_it():
    request = httpx.Request("POST", "http://127.0.0.1:1234/api/v1/chat")

    rejected = httpx.Response(
        400,
        request=request,
        json={
            "error": {
                "message": "Model 'qwen3-4b-instruct-2507' does not expose reasoning configuration.",
                "type": "invalid_request",
                "param": "reasoning",
                "code": "invalid_value",
            }
        },
    )

    accepted = httpx.Response(
        200,
        request=request,
        json={"output": [{"type": "message", "content": "{}"}]},
    )

    payload = {
        "model": "qwen3-4b-instruct-2507",
        "input": "test",
        "reasoning": "off",
        "store": False,
    }

    with patch.object(lmstudio_chat.httpx, "post", side_effect=[rejected, accepted]) as post:
        response = lmstudio_chat.post_native_chat(
            "http://127.0.0.1:1234/api/v1/chat",
            headers={},
            payload=payload,
            timeout=90,
        )

    assert response.status_code == 200
    assert post.call_count == 2

    first_payload = post.call_args_list[0].kwargs["json"]
    second_payload = post.call_args_list[1].kwargs["json"]

    assert first_payload["reasoning"] == "off"
    assert "reasoning" not in second_payload
    assert payload["reasoning"] == "off"


def test_does_not_retry_for_unrelated_400():
    request = httpx.Request("POST", "http://127.0.0.1:1234/api/v1/chat")

    rejected = httpx.Response(
        400,
        request=request,
        json={
            "error": {
                "message": "Invalid model",
                "param": "model",
            }
        },
    )

    with patch.object(lmstudio_chat.httpx, "post", return_value=rejected) as post:
        response = lmstudio_chat.post_native_chat(
            "http://127.0.0.1:1234/api/v1/chat",
            headers={},
            payload={"model": "missing", "reasoning": "off"},
            timeout=90,
        )

    assert response.status_code == 400
    assert post.call_count == 1
