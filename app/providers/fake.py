"""Deterministic, credential-free provider used by CI and Render preview."""
from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import quote

from .base import (
    OAuthCallbackContext, ProviderAdapter, ProviderAdapterError,
    ProviderCallbackResult, ProviderResource, TokenLifecycleMetadata,
)


class FakeProvider(ProviderAdapter):
    def __init__(self, key: str = "fake"):
        self.key = key

    def authorization_url(self, *, state: str) -> str:
        return f"/api/provider-oauth/{quote(self.key, safe='')}/authorize?state={quote(state, safe='')}"

    def validate_callback(
        self, *, context: OAuthCallbackContext, code: str, provider_error: str = "",
    ) -> ProviderCallbackResult:
        now = datetime.utcnow()
        if provider_error or code == "fake-error":
            return ProviderCallbackResult(
                status="error", health="error",
                last_error=provider_error or "Simulated provider authorization error",
            )
        if code == "fake-reauth-required":
            return ProviderCallbackResult(
                status="reauth_required", health="reauth_required",
                last_error="Simulated provider reauthorization requirement",
            )
        if code != "fake-success":
            raise ProviderAdapterError("Fake provider rejected the callback code")
        labels = {
            "instagram": "Demo Instagram account",
            "facebook": "Demo Facebook Page",
            "ads": "Demo Ads account",
        }
        scope_label = context.profile_id or context.workspace_id
        account_id = (
            f"fake-account-{scope_label}" if context.provider == "fake"
            else f"fake-{context.provider}-{scope_label}"
        )
        return ProviderCallbackResult(
            status="connected",
            external_account_id=account_id,
            external_account_label=f"{labels.get(context.provider, 'Demo account')} · {scope_label}",
            granted_capabilities=context.requested_capabilities,
            granted_scopes=tuple(f"fake:{item}" for item in context.requested_capabilities),
            # This is an opaque secret-store reference, never a bearer token.
            token_reference=f"fake-vault://connection/{context.connection_id}",
            token_type="fake_reference",
            token_issued_at=now,
            token_expires_at=now + timedelta(days=30),
            refresh_supported=True,
            health="healthy",
        )

    def list_resources(self, *, token_reference: str) -> list[ProviderResource]:
        if self.key == "facebook":
            return [
                ProviderResource("fake-fb-page-1","Demo Food Page","facebook_page","facebook",{"category":"Food & beverage"}),
                ProviderResource("fake-fb-page-2","Demo Studio Page","facebook_page","facebook",{"category":"Photographer"}),
            ]
        if self.key == "instagram":
            return [
                ProviderResource("fake-ig-1","@demo_food","instagram_account","instagram",{"username":"demo_food"}),
                ProviderResource("fake-ig-2","@demo_studio","instagram_account","instagram",{"username":"demo_studio"}),
            ]
        if self.key == "ads":
            return [
                ProviderResource("fake-ad-1","Demo Ad Account","ad_account","ads",{"currency":"PLN"}),
            ]
        return []

    def disconnect(self, *, token_reference: str) -> None:
        return None

    def health(self, *, status: str, expires_at: datetime | None) -> str:
        if status == "connected" and expires_at and expires_at <= datetime.utcnow():
            return "reauth_required"
        return {
            "connected": "healthy",
            "connecting": "pending",
            "disconnected": "disconnected",
            "reauth_required": "reauth_required",
            "error": "error",
        }.get(status, "unknown")

    def token_lifecycle(
        self, *, status: str, expires_at: datetime | None, refresh_supported: bool,
    ) -> TokenLifecycleMetadata:
        expired = bool(expires_at and expires_at <= datetime.utcnow())
        return TokenLifecycleMetadata(
            expires_at=expires_at,
            refresh_supported=refresh_supported,
            reauth_required=status == "reauth_required" or (expired and not refresh_supported),
        )
