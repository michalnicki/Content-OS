from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ACCOUNTS_FILE = Path(os.getenv("CONTENT_OS_ACCOUNTS_FILE", ROOT / "secrets" / "accounts.json"))


def all_accounts() -> dict[str, Any]:
    if not ACCOUNTS_FILE.exists():
        return {}
    try:
        return json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def platform_account(profile_id: str | None, platform: str) -> dict[str, Any]:
    if not profile_id:
        return {}
    return (all_accounts().get(profile_id, {}) or {}).get(platform, {}) or {}


def configured_profiles(platform: str) -> list[str]:
    out=[]
    for profile_id, cfg in all_accounts().items():
        if isinstance(cfg, dict) and cfg.get(platform): out.append(profile_id)
    return out


def provider_connection_account(
    profile_id: str | None,
    platform: str,
    *,
    required_capability: str = "",
    connection_id: int | None = None,
) -> dict[str, Any]:
    """Resolve runtime account data from ProviderConnection + server secret store.

    When required_capability is set, only a connected ProviderConnection that explicitly
    grants that capability is eligible. Publishing code uses this to avoid legacy/env fallbacks.
    """
    if not profile_id:
        return {}
    try:
        from sqlalchemy import select
        from ..database import SessionLocal
        from ..models import ProviderConnection, ProviderConnectionStatus
        from . import provider_secret_store

        with SessionLocal() as db:
            if platform=="meta":
                statement=select(ProviderConnection).where(
                    ProviderConnection.profile_id==profile_id,
                    ProviderConnection.provider=="facebook",
                    ProviderConnection.connection_type=="social",
                    ProviderConnection.status==ProviderConnectionStatus.CONNECTED.value,
                )
                if connection_id is not None:
                    statement=statement.where(ProviderConnection.id==connection_id)
                row=db.scalar(statement.order_by(ProviderConnection.updated_at.desc()).limit(1))
                if not row:
                    return {}
                if required_capability:
                    try:
                        capabilities=json.loads(row.capabilities_json or "[]")
                    except Exception:
                        capabilities=[]
                    if required_capability not in capabilities:
                        return {}
                secret=provider_secret_store.get(row.token_reference)
                try:
                    metadata=json.loads(row.metadata_json or "{}")
                except Exception:
                    metadata={}
                page_id=str(metadata.get("selected_resource_id") or secret.get("selected_page_id") or "")
                page_token=str(secret.get("selected_page_access_token") or "")
                if not page_id or not page_token:
                    return {}
                return {
                    "access_token":page_token,
                    "page_id":page_id,
                    "ig_user_id":str(metadata.get("instagram_business_account_id") or ""),
                    "source":"provider_connection",
                    "connection_id":row.id,
                }
    except Exception:
        return {}
    return {}
