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


def _get_remote(attempt: PublicationAttempt) -> str:
    try:
        data = json.loads(attempt.result_json or "{}")
    except (TypeError, ValueError):
        data = {}
    remote_id = str(data.get("remote_post_id") or "")
    if not remote_id:
        raise RuntimeError("Brak potwierdzonego identyfikatora zaplanowanego posta Meta.")
    return remote_id


def scheduled_attempt(db: Session, post: Post) -> PublicationAttempt | None:
    attempt = _attempt(db, post)
    return attempt if attempt and attempt.status == REMOTE_SCHEDULED else None


def schedule_page(db: Session, post: Post) -> dict:
    if post.status not in {PipelineStatus.WAITING_FOR_HUMAN.value, PipelineStatus.APPROVED.value,
                           PipelineStatus.SCHEDULED.value}:
        raise ValueError("Nie można zaplanować w Meta posta o obecnym statusie.")
    if "facebook" not in json.loads(post.platforms or "[]") or len(json.loads(post.platforms or "[]")) != 1:
        raise ValueError("Planowanie Meta dotyczy posta kierowanego tylko na Facebooka.")
    if not post.publish_at:
        raise ValueError("Wybierz termin publikacji.")
    policy = db.get(ProfilePolicy, post.profile_id)
    if not policy or not policy.publishing_enabled:
        raise ValueError("Publikowanie dla tego profilu jest wyłączone.")
    epoch = _epoch(db, post, post.publish_at)
    existing = _attempt(db, post)
    if existing and existing.status not in {"PENDING", "STAGED", "STAGING_RETRY", "FAILED"}:
        raise ValueError("Post ma rozpoczętą lub niejednoznaczną publikację. Najpierw wyjaśnij jej stan.")
    links = sorted(post.asset_links, key=lambda x: x.position)
    if len(links) > 1 or any(x.asset.media_type != "image" for x in links):
        raise ValueError("Planowanie Meta obsługuje obecnie tekst lub jedno zdjęcie.")
    image_path = ""
    if links:
        image_path = links[0].asset.path
        if image_path.startswith("drive:"):
            # Resolve Google Drive media before recording any remote Meta attempt.
            image_path = str(google_drive_api.download_file(image_path[6:]))
        from pathlib import Path
        if not Path(image_path).is_file():
            raise ValueError("Brak pliku zdjęcia do zaplanowanej publikacji.")
    attempt = existing or PublicationAttempt(
        post_id=post.id, profile_id=post.profile_id, platform="facebook",
    )
    attempt.status = REMOTE_MUTATING
    attempt.attempts = (attempt.attempts or 0) + 1
    attempt.staged_urls_json = "[]"
    attempt.started_at = datetime.utcnow()
    attempt.not_before = None
    attempt.error = ""
    db.add(attempt)
    db.commit()  # Persist ambiguity guard BEFORE external write.
    try:
        result = meta_api.schedule_facebook_page_post(
            post.caption, epoch, profile_id=post.profile_id, image_path=image_path,
        )
    except Exception as exc:
        db.rollback()
        attempt = db.get(PublicationAttempt, attempt.id)
        attempt.status = "UNKNOWN"
        attempt.error = "Meta outcome not confirmed; manual reconciliation required"
        attempt.finished_at = datetime.utcnow()
        post = db.get(Post, post.id)
        post.status = PipelineStatus.PUBLISH_UNKNOWN.value
        db.add(attempt)
        db.add(post)
        db.commit()
        raise RuntimeError("Planowanie Meta ma niepotwierdzony wynik. Nie ponawiaj bez sprawdzenia w Meta Business Suite.") from exc
    attempt.status = REMOTE_SCHEDULED
    attempt.result_json = json.dumps(result)
    attempt.finished_at = datetime.utcnow()
    post.status = PipelineStatus.SCHEDULED.value
    post.external_id = "meta-scheduled:" + result["remote_post_id"]
    db.add(attempt)
    db.add(post)
    db.commit()
    return {"ok": True, "post_id": post.id, "meta_scheduled": True,
            "meta_post_id": result["remote_post_id"], "scheduled_epoch": result["scheduled_epoch"]}


def change_remote(db: Session, post: Post, new_time: datetime) -> dict:
    attempt = scheduled_attempt(db, post)
    if not attempt:
        raise ValueError("Post nie ma potwierdzonego terminu w Meta.")
    epoch = _epoch(db, post, new_time)
    remote_id = _get_remote(attempt)
    attempt.status = REMOTE_MUTATING
    db.commit()
    try:
        meta_api.update_facebook_page_schedule(post.profile_id, remote_id, epoch)
    except Exception as exc:
        _mark_unknown(db, post.id, attempt.id, exc)
        raise RuntimeError("Zmiana terminu w Meta nie została potwierdzona. Sprawdź Meta Planner.") from exc
    attempt.status = REMOTE_SCHEDULED
    post.publish_at = new_time
    db.add(attempt)
    db.add(post)
    db.commit()
    return {"post_id": post.id, "status": post.status, "publish_at": post.publish_at, "meta_scheduled": True}


def publish_remote_now(db: Session, post: Post) -> dict:
    attempt = scheduled_attempt(db, post)
    if not attempt:
        raise ValueError("Post nie ma potwierdzonego terminu w Meta.")
    remote_id = _get_remote(attempt)
    attempt.status = REMOTE_MUTATING
    db.commit()
    try:
        meta_api.publish_scheduled_facebook_now(post.profile_id, remote_id)
    except Exception as exc:
        _mark_unknown(db, post.id, attempt.id, exc)
        raise RuntimeError("Wcześniejsza publikacja w Meta nie została potwierdzona. Nie próbuj ponownie bez weryfikacji.") from exc
    attempt.status = "SUCCEEDED"
    attempt.result_json = json.dumps({"platform": "facebook", "remote_post_id": remote_id})
    post.status = PipelineStatus.PUBLISHED.value
    post.published_at = datetime.utcnow()
    post.external_id = remote_id
    db.add(attempt)
    db.add(post)
    db.commit()
    return {"ok": True, "post_id": post.id, "status": post.status, "meta_post_id": remote_id}


def remove_remote(db: Session, post: Post) -> dict:
    attempt = scheduled_attempt(db, post)
    if not attempt:
        raise ValueError("Post nie ma potwierdzonego terminu w Meta.")
    remote_id = _get_remote(attempt)
    attempt.status = REMOTE_MUTATING
    db.commit()
    try:
        meta_api.delete_scheduled_facebook_post(post.profile_id, remote_id)
    except Exception as exc:
        _mark_unknown(db, post.id, attempt.id, exc)
        raise RuntimeError("Usunięcie posta z Meta Planner nie zostało potwierdzone.") from exc
    attempt.status = "CANCELLED"
    post.status = PipelineStatus.REJECTED.value
    post.publish_at = None
    post.external_id = None
    db.add(attempt)
    db.add(post)
    db.commit()
    return {"post_id": post.id, "cancelled": True, "meta_deleted": True}


def _mark_unknown(db: Session, post_id: int, attempt_id: int, exc: Exception) -> None:
    db.rollback()
    attempt = db.get(PublicationAttempt, attempt_id)
    post = db.get(Post, post_id)
    attempt.status = "UNKNOWN"
    attempt.error = "Meta outcome not confirmed; manual reconciliation required"
    post.status = PipelineStatus.PUBLISH_UNKNOWN.value
    db.add(attempt)
    db.add(post)
    db.commit()
