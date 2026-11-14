from __future__ import annotations
import os, time
import httpx
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from .integration_base import IntegrationStatus
from .account_config import platform_account, configured_profiles, provider_connection_account

GRAPH_VERSION = "v22.0"
_bound_account = ContextVar("meta_bound_account", default=None)

@contextmanager
def bound_account(profile_id, account):
    """Snapshot credentials once per operation; never switch Page mid-write."""
    token = _bound_account.set((profile_id, dict(account)))
    try:
        yield
    finally:
        _bound_account.reset(token)


def cfg(profile_id: str | None = None):
    runtime = provider_connection_account(profile_id, "meta")
    legacy = platform_account(profile_id, "meta")
    return {
        "access_token": str(runtime.get("access_token") or legacy.get("access_token") or os.getenv("META_ACCESS_TOKEN", "")).strip(),
        "page_id": str(runtime.get("page_id") or legacy.get("page_id") or os.getenv("META_PAGE_ID", "")).strip(),
        "ig_user_id": str(runtime.get("ig_user_id") or legacy.get("ig_user_id") or os.getenv("META_IG_USER_ID", "")).strip(),
        "graph_version": os.getenv("META_GRAPH_VERSION", "").strip() or GRAPH_VERSION,
    }

def _publish_cfg(profile_id: str | None = None):
    bound = _bound_account.get()
    if bound is not None:
        if bound[0] != profile_id:
            raise RuntimeError("Destination profile mismatch")
        return bound[1]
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
        "graph_version": os.getenv("META_GRAPH_VERSION", "").strip() or GRAPH_VERSION,
    }

def base():
    v=os.getenv("META_GRAPH_VERSION", "").strip() or GRAPH_VERSION
    return f"https://graph.facebook.com/{v}"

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


def upload_facebook_photo_file(local_path: str, *, profile_id: str,
                               published: bool = True, caption: str = "") -> dict[str, Any]:
    """Direct multipart upload to selected Page; never needs public R2 media URL."""
    import mimetypes
    from pathlib import Path
    path = Path(local_path)
    if not path.is_file():
        raise FileNotFoundError("Nie znaleziono lokalnego zdjęcia: " + str(path))
    account = _publish_cfg(profile_id)
    page_id = account["page_id"]
    if not page_id:
        raise RuntimeError("Brak wybranej strony Facebook")
    guessed = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    with path.open("rb") as source:
        response = httpx.post(
            f"{base()}/{page_id}/photos",
            data={"access_token": account["access_token"], "published": str(published).lower(),
                  "caption": caption if published else ""},
            files={"source": (path.name, source, guessed)},
            timeout=90,
        )
    if not response.is_success:
        raise RuntimeError(f"Facebook odrzucił upload zdjęcia (HTTP {response.status_code}).")
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("Facebook nie zwrócił poprawnej odpowiedzi po wysłaniu zdjęcia.") from exc
    if not isinstance(data, dict) or not data.get("id"):
        raise RuntimeError("Meta nie potwierdziło otrzymania zdjęcia.")
    return data


def publish_facebook_local_photo(local_path: str, caption: str = "",
                                 profile_id: str | None = None) -> dict[str, Any]:
    if not profile_id:
        raise RuntimeError("Publikowanie wymaga wybranego profilu.")
    return upload_facebook_photo_file(local_path, profile_id=profile_id,
                                      published=True, caption=caption)


def schedule_facebook_page_post(
    message: str, scheduled_epoch: int, *, profile_id: str,
    image_url: str = "", image_path: str = "", on_created=None,
) -> dict[str, Any]:
    """Create a real Meta-scheduled Page feed post, not a local queue item."""
    page = _publish_cfg(profile_id)["page_id"]
    if not page:
        raise RuntimeError("No selected Facebook Page")
    payload = {
        "message": message,
        "published": "false",
        "scheduled_publish_time": str(scheduled_epoch),
    }
    if image_path or image_url:
        # A photo upload alone does not create a Planner-visible feed post.
        if image_path:
            media = upload_facebook_photo_file(image_path, profile_id=profile_id, published=False)
        else:
            media = _request("POST", f"{page}/photos", profile_id=profile_id, publish=True,
                             params={"url": image_url, "published": "false"})
        media_id = str(media.get("id") or "")
        if not media_id:
            raise RuntimeError("Meta nie potwierdziło przygotowania zdjęcia")
        import json
        payload["attached_media"] = json.dumps([{"media_fbid": media_id}])
        payload["unpublished_content_type"] = "SCHEDULED"
    created = _request("POST", f"{page}/feed", profile_id=profile_id, publish=True, params=payload)
    remote_id = str(created.get("id") or "")
    if not remote_id:
        raise RuntimeError("Meta nie zwróciło identyfikatora zaplanowanego posta")
    if on_created:
        on_created(remote_id)
    checked = _request("GET", remote_id, profile_id=profile_id, publish=True,
                       params={"fields": "id,is_published,scheduled_publish_time"})
    if str(checked.get("id") or "") != remote_id or checked.get("is_published") is not False:
        raise RuntimeError("Nie można potwierdzić zaplanowania posta w Meta")
    actual = checked.get("scheduled_publish_time")
    try:
        exact = int(float(actual))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Meta nie zwróciło terminu zaplanowanej publikacji") from exc
    if abs(exact-scheduled_epoch)>60:
        raise RuntimeError("Meta zapisało inną godzinę publikacji")
    return {"remote_post_id": remote_id, "scheduled_epoch": exact, "page_id": page}


def scheduled_page_posts(profile_id: str) -> list[dict]:
    """Complete Page scheduled-post read model; cursor pagination only."""
    page = _publish_cfg(profile_id)["page_id"]
    rows, seen, after = [], set(), None
    while True:
        params = {"fields": "id,message,is_published,scheduled_publish_time,permalink_url", "limit": "100"}
        if after:
            params["after"] = after
        data = _request("GET", f"{page}/scheduled_posts", profile_id=profile_id, publish=True, params=params)
        if not isinstance(data.get("data"), list):
            raise RuntimeError("Incomplete Meta scheduled-post response")
        rows.extend(data["data"])
        paging = data.get("paging") or {}
        if not paging.get("next"):
            return rows
        after = (paging.get("cursors") or {}).get("after")
        if not after or after in seen:
            raise RuntimeError("Incomplete Meta scheduled-post pagination")
        seen.add(after)


def read_page_post(profile_id: str, remote_id: str) -> dict:
    return _request("GET", remote_id, profile_id=profile_id, publish=True,
                    params={"fields": "id,is_published,scheduled_publish_time,permalink_url"})


def update_facebook_page_schedule(profile_id: str, remote_id: str, scheduled_epoch: int) -> dict[str, Any]:
    _request("POST", remote_id, profile_id=profile_id, publish=True,
             params={"scheduled_publish_time": str(scheduled_epoch)})
    checked = _request("GET", remote_id, profile_id=profile_id, publish=True,
                       params={"fields": "id,is_published,scheduled_publish_time"})
    try:
        actual = int(float(checked.get("scheduled_publish_time")))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Nie można potwierdzić nowej godziny w Meta") from exc
    if str(checked.get("id") or "") != remote_id or checked.get("is_published") is not False or abs(actual-scheduled_epoch)>60:
        raise RuntimeError("Meta nie potwierdziło zmiany terminu")
    return {"remote_post_id": remote_id, "scheduled_epoch": actual}


def publish_scheduled_facebook_now(profile_id: str, remote_id: str) -> dict[str, Any]:
    _request("POST", remote_id, profile_id=profile_id, publish=True,
             params={"is_published": "true"})
    checked = _request("GET", remote_id, profile_id=profile_id, publish=True,
                       params={"fields": "id,is_published"})
    if str(checked.get("id") or "") != remote_id or checked.get("is_published") is not True:
        raise RuntimeError("Meta nie potwierdziło wcześniejszej publikacji")
    return {"remote_post_id": remote_id, "published": True}


def delete_scheduled_facebook_post(profile_id: str, remote_id: str) -> dict[str, Any]:
    result = _request("DELETE", remote_id, profile_id=profile_id, publish=True)
    if result.get("success") is not True:
        raise RuntimeError("Meta nie potwierdziło usunięcia zaplanowanego posta")
    return {"remote_post_id": remote_id, "deleted": True}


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
