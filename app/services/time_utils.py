from __future__ import annotations
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

def timezone_name()->str:
    return os.getenv("CONTENT_OS_TIMEZONE","Europe/Warsaw").strip() or "Europe/Warsaw"

def zone()->ZoneInfo:
    try:
        return ZoneInfo(timezone_name())
    except Exception:
        return ZoneInfo("UTC")

def local_now()->datetime:
    """Naive local datetime used for user-facing schedules stored in SQLite."""
    return datetime.now(zone()).replace(tzinfo=None)

def utc_now()->datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def utc_naive_to_local(value:datetime)->datetime:
    if value.tzinfo is None:
        value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(zone()).replace(tzinfo=None)

def parse_external_to_utc_naive(value:str)->datetime:
    parsed=datetime.fromisoformat(str(value).replace("Z","+00:00"))
    if parsed.tzinfo is None:
        parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)
