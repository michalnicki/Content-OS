from __future__ import annotations

import os

from .base import ProviderAdapter
from .fake import FakeProvider

_PROVIDERS: dict[str, ProviderAdapter] = {"fake": FakeProvider()}


def _enabled(key: str) -> bool:
    if key != "fake":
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
