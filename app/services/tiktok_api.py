from __future__ import annotations
import os
import httpx
from typing import Any
from .integration_base import IntegrationStatus
from .account_config import platform_account, configured_profiles

BASE="https://open.tiktokapis.com"
def token(profile_id: str | None = None):
    p=platform_account(profile_id,"tiktok")
    return str(p.get("access_token") or os.getenv("TIKTOK_ACCESS_TOKEN", "")).strip()
def _headers(profile_id: str | None = None):
    t=token(profile_id)
    if not t: raise RuntimeError("Brak TIKTOK_ACCESS_TOKEN")
    return {"Authorization":f"Bearer {t}","Content-Type":"application/json; charset=UTF-8"}
def _post(path: str, payload: dict[str, Any] | None = None, profile_id: str | None = None):
    r=httpx.post(f"{BASE}{path}",headers=_headers(profile_id),json=payload,timeout=45)
    data=r.json()
    err=data.get("error",{})
    if not r.is_success or (err and err.get("code") not in (None,"ok")):
        raise RuntimeError(err.get("message") or r.text)
    return data

def status(test: bool = False) -> IntegrationStatus:
    profiles=configured_profiles("tiktok"); configured=bool(token()) or bool(profiles); connected=False; detail="Brak access tokenu"
    if configured:
        detail=(f"Konta profili: {len(profiles)}" if profiles else "Token skonfigurowany")
        if test:
            try:
                info=_post("/v2/post/publish/creator_info/query/")
                connected=True
                username=info.get("data",{}).get("creator_username","połączony")
                analytics=analytics_status()
                detail=f"TikTok: {username}; " + (
                    "video.list metrics OK" if analytics.get("available")
                    else f"posting OK, analytics unavailable: {analytics.get('detail','missing video.list scope')}"
                )
            except Exception as exc: detail=str(exc)
    return IntegrationStatus("tiktok","TikTok",configured,connected,detail,
                             ["Direct Post video", "Direct Post photo", "status publikacji", "Display API video.list metrics"])

def creator_info(profile_id: str | None = None): return _post("/v2/post/publish/creator_info/query/",profile_id=profile_id)
def publish_photo(photo_urls: list[str], title: str = "", description: str = "", privacy: str = "PUBLIC_TO_EVERYONE", auto_add_music: bool = True, profile_id: str | None = None):
    payload={"post_info":{"title":title,"description":description,"disable_comment":False,"privacy_level":privacy,"auto_add_music":auto_add_music},"source_info":{"source":"PULL_FROM_URL","photo_cover_index":0,"photo_images":photo_urls},"post_mode":"DIRECT_POST","media_type":"PHOTO"}
    return _post("/v2/post/publish/content/init/",payload,profile_id=profile_id)
def publish_video_url(video_url: str, caption: str = "", privacy: str = "PUBLIC_TO_EVERYONE", profile_id: str | None = None):
    payload={"post_info":{"title":caption,"privacy_level":privacy,"disable_duet":False,"disable_comment":False,"disable_stitch":False},"source_info":{"source":"PULL_FROM_URL","video_url":video_url}}
    return _post("/v2/post/publish/video/init/",payload,profile_id=profile_id)
def fetch_status(publish_id: str, profile_id: str | None = None): return _post("/v2/post/publish/status/fetch/",{"publish_id":publish_id},profile_id=profile_id)


def list_videos(profile_id: str | None = None, max_count: int = 20, cursor: int | None = None):
    fields="id,create_time,title,video_description,duration,share_url,like_count,comment_count,share_count,view_count,is_aigc"
    payload={"max_count":max(1,min(int(max_count),20))}
    if cursor is not None:
        payload["cursor"]=int(cursor)
    return _post(f"/v2/video/list/?fields={fields}",payload,profile_id=profile_id)


def analytics_status(profile_id: str | None = None) -> dict[str, Any]:
    if not token(profile_id):
        return {"configured":False,"available":False,"detail":"Brak tokenu TikTok"}
    try:
        data=list_videos(profile_id=profile_id,max_count=1)
        return {
            "configured":True,
            "available":True,
            "detail":"video.list działa",
            "sample_count":len(((data.get("data") or {}).get("videos") or (data.get("data") or {}).get("video_list") or [])),
        }
    except Exception as exc:
        return {
            "configured":True,
            "available":False,
            "detail":str(exc),
            "hint":"Token musi obejmować scope video.list dla własnych statystyk.",
        }
