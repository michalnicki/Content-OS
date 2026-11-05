from __future__ import annotations

import os

from .base import ProviderAdapter
from .fake import FakeProvider
from .meta_facebook import MetaFacebookProvider

# Credential-free preview aliases. Real adapters replace these independently.
FAKE_PROVIDER_KEYS = {"fake", "instagram", "ads"}
_PROVIDERS: dict[str, ProviderAdapter] = {
    key: FakeProvider(key) for key in sorted(FAKE_PROVIDER_KEYS)
}
if os.getenv("META_APP_ID","").strip() and os.getenv("META_APP_SECRET","").strip():
    _PROVIDERS["facebook"] = MetaFacebookProvider()
else:
    _PROVIDERS["facebook"] = FakeProvider("facebook")


def _enabled(key: str) -> bool:
    provider=_PROVIDERS.get(key)
    if provider is not None and not isinstance(provider,FakeProvider):
        return True
    if key not in FAKE_PROVIDER_KEYS and key!="facebook":
        return True
    values = (
        os.getenv("CONTENT_OS_FAKE_PROVIDER_ENABLED", ""),
        os.getenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", ""),
    )
    return any(value.strip().lower() in {"1", "true", "yes"} for value in values)


def get_provider(key: str) -> ProviderAdapter:
    try:
        provider = _PROVIDERS[key]
    except KeyError as exc:
        raise ValueError(f"Unsupported provider: {key}") from exc
    if not _enabled(key):
        raise ValueError(f"Provider is disabled: {key}")
    return provider


def supported_providers() -> list[str]:
    return sorted(key for key in _PROVIDERS if _enabled(key))


def is_fake_provider(key: str) -> bool:
    provider=_PROVIDERS.get(key)
    return isinstance(provider,FakeProvider)
