from __future__ import annotations

from typing import Any

import httpx


def _reasoning_rejected(response: httpx.Response) -> bool:
    if getattr(response, "status_code", None) != 400:
        return False

    try:
        body = response.json()
    except Exception:
        return False

    if not isinstance(body, dict):
        return False

    error = body.get("error")
    if not isinstance(error, dict):
        return False

    param = str(error.get("param") or "").strip().lower()
    message = str(error.get("message") or "").strip().lower()

    return param == "reasoning" or (
        "reasoning" in message and "does not expose" in message
    )


def post_native_chat(
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float,
) -> httpx.Response:
    response = httpx.post(
        url,
        headers=headers,
        json=payload,
        timeout=timeout,
    )

    if "reasoning" not in payload or not _reasoning_rejected(response):
        return response

    retry_payload = dict(payload)
    retry_payload.pop("reasoning", None)

    return httpx.post(
        url,
        headers=headers,
        json=retry_payload,
        timeout=timeout,
    )
