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
