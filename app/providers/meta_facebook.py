from __future__ import annotations

import os
from datetime import datetime
from urllib.parse import urlencode

import httpx

from .base import (
    OAuthCallbackContext, ProviderAdapter, ProviderAdapterError,
    ProviderCallbackResult, ProviderResource, TokenLifecycleMetadata,
)
from ..services import provider_secret_store


class MetaFacebookProvider(ProviderAdapter):
    key="facebook"

    def _cfg(self)->dict:
        return {
            "app_id":os.getenv("META_APP_ID","").strip(),
            "app_secret":os.getenv("META_APP_SECRET","").strip(),
            "graph_version":os.getenv("META_GRAPH_VERSION","").strip(),
            "public_base_url":os.getenv("CONTENT_OS_PUBLIC_BASE_URL","http://127.0.0.1:8000").rstrip("/"),
        }

    def _base(self)->str:
        v=self._cfg()["graph_version"]
        return f"https://graph.facebook.com/{v}" if v else "https://graph.facebook.com"

    def _redirect_uri(self)->str:
        return self._cfg()["public_base_url"]+"/api/provider-oauth/facebook/callback"

    def authorization_url(self,*,state:str)->str:
        cfg=self._cfg()
        if not cfg["app_id"] or not cfg["app_secret"]:
            raise ValueError("Meta provider requires server-side META_APP_ID and META_APP_SECRET")
        params={
            "client_id":cfg["app_id"],
            "redirect_uri":self._redirect_uri(),
            "state":state,
            "response_type":"code",
            "scope":",".join([
                "pages_show_list",
                "pages_read_engagement",
                "pages_manage_posts",
            ]),
        }
        return "https://www.facebook.com/dialog/oauth?"+urlencode(params)

    def _exchange(self,code:str)->dict:
        cfg=self._cfg()
        r=httpx.get(
            self._base()+"/oauth/access_token",
            params={
                "client_id":cfg["app_id"],
                "client_secret":cfg["app_secret"],
                "redirect_uri":self._redirect_uri(),
                "code":code,
            },
            timeout=45,
        )
        try:data=r.json()
        except Exception:data={"raw":r.text}
        if not r.is_success or not data.get("access_token"):
            raise ProviderAdapterError(str((data.get("error") or {}).get("message") or data))
        return data

    def validate_callback(
        self,*,context:OAuthCallbackContext,code:str,provider_error:str=""
    )->ProviderCallbackResult:
        if provider_error:
            return ProviderCallbackResult(
                status="error",health="error",last_error=provider_error,
            )
        if not code:
            raise ProviderAdapterError("Meta OAuth callback is missing code")
        token=self._exchange(code)
        access_token=str(token["access_token"])
        reference=provider_secret_store.put(context.connection_id,{
            "provider":"facebook",
            "user_access_token":access_token,
        })
        return ProviderCallbackResult(
            status="connected",
            external_account_id="",
            external_account_label="Meta account connected · choose a Facebook Page",
            granted_capabilities=context.requested_capabilities,
            granted_scopes=("pages_show_list","pages_read_engagement","pages_manage_posts"),
            token_reference=reference,
            token_type="server_secret_reference",
            token_issued_at=datetime.utcnow(),
            token_expires_at=None,
            refresh_supported=False,
            health="healthy",
        )

    def _pages(self,token_reference:str)->list[dict]:
        secret=provider_secret_store.get(token_reference)
        token=str(secret.get("user_access_token") or "")
        if not token:
            raise ProviderAdapterError("Meta authorization secret is unavailable")
        # A Meta user can manage many more Pages than fit in one response.
        # Follow the opaque Graph cursor, never an untrusted paging.next URL.
        pages=[]
        seen_ids=set()
        seen_cursors=set()
        after=None
        for _ in range(100):
            params={
                "fields":"id,name,category,access_token",
                "limit":"100",
                "access_token":token,
            }
            if after:
                params["after"]=after
            try:
                r=httpx.get(self._base()+"/me/accounts",params=params,timeout=45)
                data=r.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise ProviderAdapterError("Could not retrieve Facebook Pages") from exc
            if not r.is_success or not isinstance(data,dict):
                detail=(data.get("error") or {}).get("message") if isinstance(data,dict) else ""
                raise ProviderAdapterError(str(detail or "Meta Pages request failed"))
            for page in data.get("data") or []:
                if not isinstance(page,dict):
                    continue
                page_id=str(page.get("id") or "")
                if page_id and page_id not in seen_ids:
                    pages.append(page)
                    seen_ids.add(page_id)
            cursor=str(((data.get("paging") or {}).get("cursors") or {}).get("after") or "")
            if not (data.get("paging") or {}).get("next") or not cursor or cursor in seen_cursors or not data.get("data"):
                return pages
            seen_cursors.add(cursor)
            after=cursor
        raise ProviderAdapterError("Facebook Pages pagination exceeded safe limit")

    def list_resources(self,*,token_reference:str)->list[ProviderResource]:
        rows=[]
        for page in self._pages(token_reference):
            pid=str(page.get("id") or "")
            if not pid:continue
            rows.append(ProviderResource(
                id=pid,
                label=str(page.get("name") or pid),
                resource_type="facebook_page",
                provider="facebook",
                metadata={"category":str(page.get("category") or "")},
            ))
        return rows

    def select_resource(
        self,*,token_reference:str,resource_id:str,resource_type:str,
    )->ProviderResource:
        if resource_type!="facebook_page":
            raise ProviderAdapterError("Unsupported Meta resource type")
        for page in self._pages(token_reference):
            if str(page.get("id") or "")!=resource_id:
                continue
            secret=provider_secret_store.get(token_reference)
            secret.update({
                "selected_page_id":resource_id,
                "selected_page_access_token":str(page.get("access_token") or ""),
                "selected_page_name":str(page.get("name") or resource_id),
            })
            prefix="local-secret://provider/"
            connection_id=int(token_reference[len(prefix):]) if token_reference.startswith(prefix) else 0
            if connection_id:
                provider_secret_store.put(connection_id,secret)
            return ProviderResource(
                id=resource_id,
                label=str(page.get("name") or resource_id),
                resource_type="facebook_page",
                provider="facebook",
                metadata={"category":str(page.get("category") or "")},
            )
        raise ProviderAdapterError("Facebook Page is no longer available to this Meta account")

    def disconnect(self,*,token_reference:str)->None:
        provider_secret_store.delete(token_reference)

    def health(self,*,status:str,expires_at:datetime|None)->str:
        return "healthy" if status=="connected" else status

    def token_lifecycle(
        self,*,status:str,expires_at:datetime|None,refresh_supported:bool,
    )->TokenLifecycleMetadata:
        return TokenLifecycleMetadata(
            expires_at=expires_at,
            refresh_supported=refresh_supported,
            reauth_required=status=="reauth_required",
        )
