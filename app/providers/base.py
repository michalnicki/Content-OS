"""Stable provider boundary shared by fake OAuth now and real providers later."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OAuthCallbackContext:
    connection_id: int
    actor_user_id: str
    workspace_id: str
    profile_id: str | None
    provider: str
    requested_capabilities: tuple[str, ...]


@dataclass(frozen=True)
class ProviderCallbackResult:
    status: str
    external_account_id: str = ""
    external_account_label: str = ""
    granted_capabilities: tuple[str, ...] = ()
    granted_scopes: tuple[str, ...] = ()
    token_reference: str = ""
    token_type: str = ""
    token_issued_at: datetime | None = None
    token_expires_at: datetime | None = None
    refresh_supported: bool = False
    health: str = "unknown"
    last_error: str = ""


@dataclass(frozen=True)
class ProviderResource:
    id: str
    label: str
    resource_type: str
    provider: str
    metadata: dict


@dataclass(frozen=True)
class TokenLifecycleMetadata:
    expires_at: datetime | None
    refresh_supported: bool
    reauth_required: bool


class ProviderAdapterError(Exception):
    pass


class ProviderAdapter(ABC):
    key: str

    @abstractmethod
    def authorization_url(self, *, state: str) -> str:
        """Return the provider authorization URL. State remains opaque to the adapter."""

    @abstractmethod
    def validate_callback(
        self, *, context: OAuthCallbackContext, code: str, provider_error: str = "",
    ) -> ProviderCallbackResult:
        """Validate callback data and return identity, grants and token metadata."""

    @abstractmethod
    def disconnect(self, *, token_reference: str) -> None:
        """Revoke/disconnect provider access. Must be idempotent."""

    @abstractmethod
    def health(self, *, status: str, expires_at: datetime | None) -> str:
        """Return a normalized connection health value."""

    def list_resources(self, *, token_reference: str) -> list[ProviderResource]:
        """Return selectable provider resources after authorization."""
        return []

    def select_resource(
        self, *, token_reference: str, resource_id: str, resource_type: str,
    ) -> ProviderResource:
        for row in self.list_resources(token_reference=token_reference):
            if row.id == resource_id and row.resource_type == resource_type:
                return row
        raise ProviderAdapterError("Provider resource not found")

    @abstractmethod
    def token_lifecycle(
        self, *, status: str, expires_at: datetime | None, refresh_supported: bool,
    ) -> TokenLifecycleMetadata:
        """Describe refresh/reauthorization needs without exposing token material."""
