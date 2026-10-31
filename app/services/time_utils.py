from __future__ import annotations
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

def timezone_name()->str:
    return os.getenv("CONTENT_OS_TIMEZONE","Europe/Warsaw").strip() or "Europe/Warsaw"

def zone(name: str | None = None):
    target=(name or timezone_name()).strip()
    try:
        return ZoneInfo(target)
    except Exception:
        try:
            return ZoneInfo("UTC")
        except Exception:
            return timezone.utc

def local_now(name: str | None = None)->datetime:
    """Naive local datetime used for user-facing schedules stored in SQLite."""
    return datetime.now(zone(name)).replace(tzinfo=None)

def utc_now()->datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def utc_naive_to_local(value:datetime, name: str | None = None)->datetime:
    if value.tzinfo is None:
        value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(zone(name)).replace(tzinfo=None)

def parse_external_to_utc_naive(value:str)->datetime:
    parsed=datetime.fromisoformat(str(value).replace("Z","+00:00"))
    if parsed.tzinfo is None:
        parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)
