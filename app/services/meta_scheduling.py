"""Safe Meta-native Page scheduling distinct from Content OS local queue."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PipelineStatus, Post, ProfilePolicy, PublicationAttempt
from . import meta_api, google_drive_api


REMOTE_SCHEDULED = "REMOTE_SCHEDULED"
REMOTE_MUTATING = "REMOTE_CALL_STARTED"
AMBIGUOUS = {"UNKNOWN", REMOTE_MUTATING}


def _attempt(db: Session, post: Post) -> PublicationAttempt | None:
    return db.scalar(select(PublicationAttempt).where(
        PublicationAttempt.post_id == post.id,
        PublicationAttempt.platform == "facebook",
    ))


def _epoch(db: Session, post: Post, requested: datetime) -> int:
    if requested is None:
        raise ValueError("Wybierz termin publikacji.")
    policy = db.get(ProfilePolicy, post.profile_id)
    name = (policy.audience_timezone or policy.timezone) if policy else "Europe/Warsaw"
    tz = ZoneInfo(name)
    aware = requested.replace(tzinfo=tz) if requested.tzinfo is None else requested.astimezone(tz)
    # Reject nonexistent spring DST times instead of silently moving the post.
    roundtrip = aware.astimezone(timezone.utc).astimezone(tz)
    if requested.tzinfo is None and roundtrip.replace(tzinfo=None) != requested:
        raise ValueError("Ta godzina nie istnieje w strefie odbiorców (zmiana czasu).")
    now = datetime.now(timezone.utc)
    if not (now + timedelta(minutes=20) <= aware.astimezone(timezone.utc) <= now + timedelta(days=29)):
        raise ValueError("Meta: wybierz termin od 20 minut do 29 dni w przyszłości.")
    return int(aware.timestamp())


# Compatibility entrypoints for callers predating durable distributions.
def scheduled_attempt(db, post):
    from . import distribution_service as distributions
    row = distributions.get(db, post)
    return row if row and row.state == "REMOTE_SCHEDULED" else None


def schedule_page(db, post):
    from .distribution_service import schedule, get
    row = get(db, post)
    if row and row.remote_id:
        raise ValueError("Post ma już obiekt Meta. Użyj zmiany terminu lub synchronizacji.")
    return schedule(db, post)


def change_remote(db, post, new_time):
    from .distribution_service import operate
    return operate(db, post, "RESCHEDULE", new_time)


def publish_remote_now(db, post):
    from .distribution_service import operate
    return operate(db, post, "PUBLISH_NOW")


def remove_remote(db, post):
    from .distribution_service import operate
    return operate(db, post, "CANCEL")
