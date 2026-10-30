from __future__ import annotations
import os
import httpx
from typing import Any
from .integration_base import IntegrationStatus


def base_url(): return os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").strip().rstrip("/")


def status(test: bool = False) -> IntegrationStatus:
    configured = bool(base_url())
    connected = False
    detail = base_url()
    if test:
        try:
            r=httpx.get(f"{base_url()}/system_stats",timeout=4); r.raise_for_status(); connected=True; detail="ComfyUI online"
        except Exception as exc: detail=f"Offline: {exc}"
    return IntegrationStatus("comfyui", "ComfyUI", configured, connected, detail,
                             ["generowanie modelki AI", "workflow queue", "historia outputów"])


def queue_prompt(workflow: dict[str, Any], client_id: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"prompt": workflow}
    if client_id: payload["client_id"] = client_id
    r=httpx.post(f"{base_url()}/prompt",json=payload,timeout=30); r.raise_for_status(); return r.json()
