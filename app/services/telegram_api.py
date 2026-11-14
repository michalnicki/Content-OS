from __future__ import annotations
import os
import httpx
from typing import Any
from .integration_base import IntegrationStatus


def _token(): return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
def _chat_id(): return os.getenv("TELEGRAM_CHAT_ID", "").strip()
def _base():
    if not _token(): raise RuntimeError("Brak TELEGRAM_BOT_TOKEN")
    return f"https://api.telegram.org/bot{_token()}"


def status(test: bool = False) -> IntegrationStatus:
    configured = bool(_token())
    connected = False
    detail = "Brak tokenu bota"
    if configured:
        detail = "Token skonfigurowany"
        if test:
            try:
                r = httpx.get(f"{_base()}/getMe", timeout=15); r.raise_for_status()
                data=r.json(); connected=bool(data.get("ok")); detail=f"Bot: @{data.get('result',{}).get('username','?')}"
            except Exception as exc: detail=str(exc)
    return IntegrationStatus("telegram", "Telegram Bot", configured, connected, detail,
                             ["approve/reject", "alerty", "podsumowania"])


def send_message(text: str, chat_id: str | None = None, reply_markup: dict[str, Any] | None = None) -> dict[str, Any]:
    target = chat_id or _chat_id()
    if not target: raise RuntimeError("Brak TELEGRAM_CHAT_ID")
    payload: dict[str, Any] = {"chat_id": target, "text": text, "parse_mode": "HTML"}
    if reply_markup: payload["reply_markup"] = reply_markup
    r=httpx.post(f"{_base()}/sendMessage", json=payload, timeout=20); r.raise_for_status(); return r.json()


def send_photo(local_path: str, caption: str = "", chat_id: str | None = None,
               reply_markup: dict[str, Any] | None = None) -> dict[str, Any]:
    target = chat_id or _chat_id()
    if not target: raise RuntimeError("Brak TELEGRAM_CHAT_ID")
    data: dict[str, Any] = {"chat_id": target, "caption": caption[:1024], "parse_mode": "HTML"}
    if reply_markup:
        import json
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    with open(local_path, "rb") as fh:
        r=httpx.post(f"{_base()}/sendPhoto",data=data,files={"photo":fh},timeout=60)
    r.raise_for_status()
    return r.json()



def send_video(local_path: str, caption: str = "", chat_id: str | None = None,
               reply_markup: dict[str, Any] | None = None) -> dict[str, Any]:
    target = chat_id or _chat_id()
    if not target: raise RuntimeError("Brak TELEGRAM_CHAT_ID")
    data: dict[str, Any] = {"chat_id": target, "caption": caption[:1024], "parse_mode": "HTML", "supports_streaming": "true"}
    if reply_markup:
        import json
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    with open(local_path, "rb") as fh:
        r=httpx.post(f"{_base()}/sendVideo",data=data,files={"video":fh},timeout=120)
    r.raise_for_status()
    return r.json()

def get_updates(offset: int | None = None, timeout: int = 20) -> dict[str, Any]:
    params: dict[str, Any] = {"timeout": max(0, min(timeout, 50)), "allowed_updates": '["callback_query"]'}
    if offset is not None:
        params["offset"] = offset
    r=httpx.get(f"{_base()}/getUpdates",params=params,timeout=max(25,timeout+5))
    r.raise_for_status()
    return r.json()

def answer_callback(callback_query_id: str, text: str = "") -> dict[str, Any]:
    r=httpx.post(f"{_base()}/answerCallbackQuery",json={
        "callback_query_id":callback_query_id,
        "text":text[:180],
    },timeout=20)
    r.raise_for_status()
    return r.json()
