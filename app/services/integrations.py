from __future__ import annotations
from .integration_base import IntegrationStatus
from . import google_drive_api, r2_api, telegram_api, comfyui_api, meta_api, tiktok_api
from .openai_copy import api_status


def openai_status(test: bool = False) -> IntegrationStatus:
    s=api_status(); configured=bool(s.get("connected")); connected=configured; detail=f"Model: {s.get('model','?')}" if configured else "Brak OPENAI_API_KEY"
    if test and configured:
        try:
            from openai import OpenAI
            client=OpenAI(); client.models.retrieve(s.get("model")); connected=True; detail=f"OpenAI działa · {s.get('model')}"
        except Exception as exc: connected=False; detail=str(exc)
    return IntegrationStatus("openai","OpenAI",configured,connected,detail,["Copy Studio","vision/QA","klasyfikacja"])

CONNECTORS = {
    "openai": openai_status,
    "google_drive": google_drive_api.status,
    "meta": meta_api.status,
    "tiktok": tiktok_api.status,
    "telegram": telegram_api.status,
    "r2": r2_api.status,
    "comfyui": comfyui_api.status,
}

def all_statuses(test: bool = False) -> list[dict]:
    return [fn(test).to_dict() for fn in CONNECTORS.values()]

def test_one(key: str) -> dict:
    if key not in CONNECTORS: raise KeyError(key)
    return CONNECTORS[key](True).to_dict()
