"""External provider adapter contracts and implementations."""

from .registry import get_provider, is_fake_provider, supported_providers

__all__ = ["get_provider", "is_fake_provider", "supported_providers"]
