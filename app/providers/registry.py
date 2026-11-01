from __future__ import annotations

import os

from .base import ProviderAdapter
from .fake import FakeProvider

# These are distinct account-connection keys, even in the credential-free
# preview simulator. C4 can replace each adapter independently without merging
# Instagram, Facebook Page, and Ads lifecycle into one "meta" connection.
FAKE_PROVIDER_KEYS = {"fake", "instagram", "facebook", "ads"}
_PROVIDERS: dict[str, ProviderAdapter] = {
    key: FakeProvider(key) for key in sorted(FAKE_PROVIDER_KEYS)
}


def _enabled(key: str) -> bool:
    if key not in FAKE_PROVIDER_KEYS:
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
    return key in FAKE_PROVIDER_KEYS
