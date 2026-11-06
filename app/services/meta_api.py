from __future__ import annotations
import os, time
import httpx
from typing import Any
from .integration_base import IntegrationStatus
from .account_config import platform_account, configured_profiles, provider_connection_account


def cfg(profile_id: str | None = None):
    runtime = provider_connection_account(profile_id, "meta")
    legacy = platform_account(profile_id, "meta")
    return {
        "access_token": str(runtime.get("access_token") or legacy.get("access_token") or os.getenv("META_ACCESS_TOKEN", "")).strip(),
        "page_id": str(runtime.get("page_id") or legacy.get("page_id") or os.getenv("META_PAGE_ID", "")).strip(),
        "ig_user_id": str(runtime.get("ig_user_id") or legacy.get("ig_user_id") or os.getenv("META_IG_USER_ID", "")).strip(),
        "graph_version": os.getenv("META_GRAPH_VERSION", "").strip(),
    }

def _publish_cfg(profile_id: str | None = None):
    if not profile_id:
        raise RuntimeError("Publish wymaga konkretnego profilu Content OS")
    runtime = provider_connection_account(profile_id, "meta", required_capability="publish")
    access_token = str(runtime.get("access_token") or "").strip()
    page_id = str(runtime.get("page_id") or "").strip()
    ig_user_id = str(runtime.get("ig_user_id") or "").strip()
    if not access_token:
        raise RuntimeError("Brak aktywnego ProviderConnection z uprawnieniem publish dla tego profilu")
    if not page_id and not ig_user_id:
        raise RuntimeError("Brak jawnie wybranego konta/strony publikacji dla tego profilu")
    return {
        "access_token": access_token,
        "page_id": page_id,
        "ig_user_id": ig_user_id,
        "graph_version": os.getenv("META_GRAPH_VERSION", "").strip(),
    }

def base():
    v=os.getenv("META_GRAPH_VERSION", "").strip()
    return f"https://graph.facebook.com/{v}" if v else "https://graph.facebook.com"

def _request(method: str, path: str, profile_id: str | None = None, publish: bool = False, **kwargs):
    c=_publish_cfg(profile_id) if publish else cfg(profile_id)
    if not c["access_token"]: raise RuntimeError("Brak META_ACCESS_TOKEN")
    params=kwargs.pop("params",{}) or {}; params.setdefault("access_token",c["access_token"])
    r=httpx.request(method,f"{base()}/{path.lstrip('/')}",params=params,timeout=45,**kwargs)
    try: payload=r.json()
    except Exception: payload={"raw":r.text}
    if not r.is_success: raise RuntimeError(payload.get("error",{}).get("message") or r.text)
    return payload

def status(test: bool = False) -> IntegrationStatus:
    c=cfg(); profiles=configured_profiles("meta"); configured=bool(c["access_token"] and (c["page_id"] or c["ig_user_id"])) or bool(profiles)
    connected=False; detail="Uzupełnij token i ID konta/strony"
    if configured:
        detail=(f"Konta profili: {len(profiles)}" if profiles else "Konfiguracja gotowa")
        if test:
            try:
                data=_request("GET","me",params={"fields":"id,name"}); connected=True; detail=f"Meta token działa: {data.get('name',data.get('id','OK'))}"
            except Exception as exc: detail=str(exc)
    return IntegrationStatus("meta", "Meta · Instagram / Facebook", configured, connected, detail,
                             ["Instagram photo/carousel/reel", "Facebook Page text/photo", "insights później"])

def _ig_id(profile_id: str | None = None):
    v=_publish_cfg(profile_id)["ig_user_id"]
    if not v: raise RuntimeError("Brak META_IG_USER_ID")
    return v

def publish_instagram_photo(image_url: str, caption: str = "", profile_id: str | None = None) -> dict[str, Any]:
    ig=_ig_id(profile_id); created=_request("POST",f"{ig}/media",profile_id=profile_id,publish=True,params={"image_url":image_url,"caption":caption})
    return _request("POST",f"{ig}/media_publish",profile_id=profile_id,publish=True,params={"creation_id":created["id"]})

def publish_instagram_carousel(image_urls: list[str], caption: str = "", profile_id: str | None = None) -> dict[str, Any]:
    if not 2 <= len(image_urls) <= 10: raise ValueError("Instagram carousel wymaga 2–10 elementów")
    children=[]
    for url in image_urls:
        ig=_ig_id(profile_id); child=_request("POST",f"{ig}/media",profile_id=profile_id,publish=True,params={"image_url":url,"is_carousel_item":"true"}); children.append(child["id"])
    ig=_ig_id(profile_id); parent=_request("POST",f"{ig}/media",profile_id=profile_id,publish=True,params={"media_type":"CAROUSEL","children":",".join(children),"caption":caption})
    return _request("POST",f"{ig}/media_publish",profile_id=profile_id,params={"creation_id":parent["id"]})

def publish_instagram_reel(video_url: str, caption: str = "", share_to_feed: bool = True, wait_seconds: int = 120, profile_id: str | None = None) -> dict[str, Any]:
    ig=_ig_id(profile_id); created=_request("POST",f"{ig}/media",profile_id=profile_id,publish=True,params={"media_type":"REELS","video_url":video_url,"caption":caption,"share_to_feed":str(share_to_feed).lower()})
    cid=created["id"]
    deadline=time.time()+wait_seconds
    while time.time()<deadline:
        st=_request("GET",cid,profile_id=profile_id,publish=True,params={"fields":"status_code"}).get("status_code")
        if st=="FINISHED": break
        if st in {"ERROR","EXPIRED"}: raise RuntimeError(f"Meta media container: {st}")
        time.sleep(3)
    return _request("POST",f"{ig}/media_publish",profile_id=profile_id,publish=True,params={"creation_id":cid})

def publish_facebook_text(message: str, profile_id: str | None = None) -> dict[str, Any]:
    page=_publish_cfg(profile_id)["page_id"]
    if not page: raise RuntimeError("Brak META_PAGE_ID")
    return _request("POST",f"{page}/feed",profile_id=profile_id,publish=True,params={"message":message})

def publish_facebook_photo(image_url: str, caption: str = "", profile_id: str | None = None) -> dict[str, Any]:
    page=_publish_cfg(profile_id)["page_id"]
    if not page: raise RuntimeError("Brak META_PAGE_ID")
    return _request("POST",f"{page}/photos",profile_id=profile_id,publish=True,params={"url":image_url,"caption":caption,"published":"true"})


def test_facebook_profile(profile_id: str) -> dict[str, Any]:
    """Read-only check of the selected Facebook Page, without legacy token fallback.

    This probes the exact Page/token pair used by the publishing adapter.
    Never return access tokens or raw provider responses to the browser.
    """
    result = {
        "key": "meta",
        "name": "Meta · Facebook",
        "configured": False,
        "connected": False,
        "detail": "",
        "capabilities": ["Facebook Page text/photo", "Odczyt strony"],
    }
    try:
        account = _publish_cfg(profile_id)
    except RuntimeError:
        result["detail"] = (
            "Brak aktywnego połączenia Facebook z prawem publikacji i wybraną stroną. "
            "Sprawdź konfigurację tego profilu."
        )
        return result

    page_id = account["page_id"]
    if not page_id:
        result["detail"] = "Nie wybrano docelowej strony Facebook."
        return result
    result["configured"] = True
    try:
        response = httpx.get(
            f"{base()}/{page_id}",
            params={"fields": "id,name", "access_token": account["access_token"]},
            timeout=20,
        )
        if not response.is_success:
            result["detail"] = (
                f"Facebook nie potwierdził dostępu do wybranej strony (HTTP {response.status_code}). "
                "Sprawdź uprawnienia lub połącz konto ponownie."
            )
            return result
        data = response.json()
        if not isinstance(data, dict) or str(data.get("id") or "") != page_id:
            result["detail"] = "Facebook zwrócił inną stronę niż ta wybrana w Content OS."
            return result
    except (httpx.HTTPError, ValueError):
        result["detail"] = "Nie udało się odczytać strony Facebook. Sprawdź połączenie i spróbuj ponownie."
        return result
    result["connected"] = True
    result["detail"] = f"Połączenie potwierdzone: {str(data.get('name') or page_id)}."
    return result
