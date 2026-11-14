"""Facebook daily workflow. Legacy status is a projection, never write authority.

One destination per post/platform in v1. Account changes require a new post;
existing distributions retain the original connection and concrete Page.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import EditorialSlot, Post, PostDistribution, ProfilePolicy, PublicationOperation, PublicationAttempt
from . import account_config, google_drive_api, meta_api

BLOCKED = {"UNKNOWN", "PUBLISHING"}


def facebook(post):
    return json.loads(post.platforms or "[]") == ["facebook"]


def get(db, post):
    return db.scalar(select(PostDistribution).where(
        PostDistribution.post_id == post.id, PostDistribution.platform == "facebook"))


def ensure(db, post):
    row = get(db, post)
    if row is None:
        row = PostDistribution(post_id=post.id, profile_id=post.profile_id, platform="facebook",
                               state="LOCAL_PLANNED" if post.publish_at else "UNSCHEDULED",
                               intended_at=post.publish_at)
        legacy = db.scalar(select(PublicationAttempt).where(
            PublicationAttempt.post_id == post.id, PublicationAttempt.platform == "facebook"))
        if legacy and legacy.status not in {"PENDING", "STAGED", "STAGING_RETRY", "FAILED", "CANCELLED"}:
            row.state = "UNKNOWN"
            row.error = "Historyczna próba wymaga weryfikacji; nie ponawiaj publikacji."
        db.add(row)
        db.flush()
    return row


def serialize(row):
    return {key: getattr(row, key) for key in (
        "id", "platform", "connection_id", "account_id", "remote_id", "state",
        "intended_at", "confirmed_at", "permalink", "reconciled_at", "error")}


def _account(post, row):
    kwargs = {"required_capability": "publish"}
    if row.connection_id is not None:
        kwargs["connection_id"] = row.connection_id
    account = account_config.provider_connection_account(post.profile_id, "meta", **kwargs)
    if not account.get("access_token") or not account.get("page_id") or not account.get("connection_id"):
        raise ValueError("Połącz Facebook z prawem publikacji i wybierz stronę tego profilu.")
    if row.profile_id != post.profile_id or (row.account_id and row.account_id != account["page_id"]):
        raise ValueError("Zmieniono stronę połączenia. Przywróć pierwotną stronę przed synchronizacją lub publikacją.")
    if (row.remote_id or row.state in BLOCKED) and not row.account_id:
        raise ValueError("Historyczna próba nie ma potwierdzonej strony. Wymaga ręcznej weryfikacji; nie ponawiaj publikacji.")
    row.connection_id = account["connection_id"]
    row.account_id = account["page_id"]
    return account


def _event(db, row, key, operation, outcome, detail):
    encoded = json.dumps(detail, sort_keys=True, default=str, ensure_ascii=False)
    db.add(PublicationOperation(distribution_id=row.id, operation_key=key, operation=operation,
        outcome=outcome, fingerprint=hashlib.sha256(encoded.encode()).hexdigest(),
        remote_id=row.remote_id, detail_json=encoded))


def _claim(db, row, operation, detail):
    # Optimistic compare-and-swap serializes ALL writers/readback for this object.
    version, previous = row.version, row.state
    if previous == "PUBLISHING":
        raise ValueError("Operacja w toku; odśwież stan. Nie ponawiaj wysyłki.")
    db.flush()
    claimed = db.execute(update(PostDistribution).where(
        PostDistribution.id == row.id, PostDistribution.version == version,
        PostDistribution.state == previous,
    ).values(state="PUBLISHING", version=version + 1), execution_options={"synchronize_session": False})
    if claimed.rowcount != 1:
        db.rollback()
        raise ValueError("Stan zmienił się w innym żądaniu. Odśwież post.")
    key = uuid.uuid4().hex
    _event(db, row, key, operation, "STARTED", detail)
    db.commit()  # Durable guard before any Meta call; no automatic write retry.
    db.refresh(row)
    return key


def _project(db, post, row):
    post.status = {"REMOTE_SCHEDULED": "SCHEDULED", "PUBLISHED": "PUBLISHED",
                   "UNKNOWN": "PUBLISH_UNKNOWN", "PUBLISHING": "PUBLISHING"}.get(row.state,
                    "APPROVED" if post.review_state == "APPROVED" else "WAITING_FOR_HUMAN")
    if row.state == "REMOTE_SCHEDULED":
        policy = db.get(ProfilePolicy, post.profile_id)
        zone = ZoneInfo((policy.audience_timezone or policy.timezone) if policy else "Europe/Warsaw")
        post.publish_at = row.confirmed_at.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)
    elif row.state == "CANCELLED":
        post.publish_at = None
    elif row.state == "PUBLISHED":
        post.published_at = post.published_at or datetime.utcnow()
        policy = db.get(ProfilePolicy, post.profile_id)
        zone = ZoneInfo((policy.audience_timezone or policy.timezone) if policy else "Europe/Warsaw")
        # Calendar shows the actual publication moment, not the abandoned future schedule.
        post.publish_at = post.published_at.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)
    for slot in db.scalars(select(EditorialSlot).where(EditorialSlot.post_id == post.id)):
        slot.status = post.status if row.state != "CANCELLED" else "CANCELLED"
        if post.publish_at:
            slot.scheduled_for = post.publish_at
    # external_id is retained solely for older analytics consumers.
    if row.remote_id:
        post.external_id = row.remote_id


def _read(db, post, row):
    if not row.remote_id:
        raise RuntimeError("Remote object ID unknown")
    scheduled = meta_api.scheduled_page_posts(post.profile_id)
    match = next((x for x in scheduled if str(x.get("id")) == row.remote_id), None)
    if match is not None:
        if match.get("is_published") is not False:
            raise RuntimeError("Inconsistent scheduled-post response")
        row.confirmed_at = datetime.fromtimestamp(int(match["scheduled_publish_time"]), timezone.utc).replace(tzinfo=None)
        row.state = "REMOTE_SCHEDULED"
    else:
        # Absence from scheduled_posts alone proves neither deletion nor publication.
        # Permission loss / Graph 'unsupported get' remains UNKNOWN, never CANCELLED.
        match = meta_api.read_page_post(post.profile_id, row.remote_id)
        if str(match.get("id")) != row.remote_id or match.get("is_published") is not True:
            raise RuntimeError("Object absent from Meta schedule; check deletion/access in Business Suite")
        row.state = "PUBLISHED"
    row.permalink = str(match.get("permalink_url") or row.permalink or "")
    row.reconciled_at = datetime.utcnow()
    row.error = ""


def _finish(db, post, row, key, operation, detail=None):
    _project(db, post, row)
    _event(db, row, key, operation, row.state, detail or serialize(row))
    db.commit()
    return {"ok": row.state not in BLOCKED, "post_id": post.id, "status": post.status,
            "distribution": serialize(row), "meta_scheduled": row.state == "REMOTE_SCHEDULED",
            "meta_post_id": row.remote_id, "publish_at": post.publish_at}


def _recover_remote_id_from_schedule(db, post, row) -> bool:
    """Recover a lost create response only when provider evidence is unique."""
    if row.remote_id:
        return False
    if not row.intended_at or not row.account_id or row.connection_id is None:
        raise RuntimeError("Brak wystarczających danych do bezpiecznego recovery Meta.")

    expected_epoch = int(row.intended_at.replace(tzinfo=timezone.utc).timestamp())
    expected_message = str(post.caption or "")
    candidates = []
    for item in meta_api.scheduled_page_posts(post.profile_id):
        if not isinstance(item, dict) or item.get("is_published") is not False:
            continue
        try:
            actual_epoch = int(float(item.get("scheduled_publish_time")))
        except (TypeError, ValueError):
            continue
        if abs(actual_epoch - expected_epoch) > 60:
            continue
        if str(item.get("message") or "") != expected_message:
            continue
        remote_id = str(item.get("id") or "").strip()
        if remote_id:
            candidates.append((remote_id, actual_epoch, str(item.get("permalink_url") or "")))

    if len(candidates) != 1:
        reason = "nie znaleziono jednoznacznego obiektu" if not candidates else "znaleziono wiele pasujących obiektów"
        raise RuntimeError(
            "Nie można bezpiecznie odzyskać identyfikatora Meta: " + reason + "."
        )

    remote_id, actual_epoch, permalink = candidates[0]
    row.remote_id = remote_id
    row.confirmed_at = datetime.fromtimestamp(actual_epoch, timezone.utc).replace(tzinfo=None)
    row.permalink = permalink or row.permalink
    row.reconciled_at = datetime.utcnow()
    row.error = ""
    _event(
        db, row, uuid.uuid4().hex, "RECOVER", "REMOTE_ID_RECEIVED",
        {
            "remote_id": remote_id,
            "scheduled_epoch": actual_epoch,
            "evidence": "unique scheduled_posts match by page/time/message",
        },
    )
    db.commit()
    return True


def reconcile(db, post):
    row = get(db, post)
    if not row or (not row.remote_id and row.state not in BLOCKED):
        raise ValueError("Brak operacji Meta do synchronizacji.")
    account = _account(post, row)
    key = _claim(db, row, "RECONCILE", {"remote_id": row.remote_id})
    try:
        with meta_api.bound_account(post.profile_id, account):
            if not row.remote_id:
                _recover_remote_id_from_schedule(db, post, row)
            _read(db, post, row)
    except Exception as exc:
        row.state = "UNKNOWN"
        row.reconciled_at = datetime.utcnow()
        row.error = (
            "Nie można jednoznacznie potwierdzić obiektu Meta. "
            + str(exc)
            + " Sprawdź Business Suite; nie ponawiaj publikacji."
        )[:2000]
    return _finish(db, post, row, key, "RECONCILE")


def operate(db: Session, post: Post, operation: str, new_time=None):
    if not facebook(post):
        raise ValueError("Ten przepływ wymaga pojedynczego celu Facebook.")
    row = ensure(db, post)
    legacy = db.scalar(select(PublicationAttempt).where(
        PublicationAttempt.post_id == post.id, PublicationAttempt.platform == "facebook"))
    if legacy and not row.remote_id and legacy.status in {"UNKNOWN", "REMOTE_CALL_STARTED", "REMOTE_SCHEDULED", "SUCCEEDED"}:
        raise ValueError("Historyczna próba Meta wymaga synchronizacji; nowa wysyłka jest zablokowana.")
    if row.state in BLOCKED:
        raise ValueError("Niepotwierdzona lub trwająca operacja. Synchronizuj; nie ponawiaj wysyłki.")
    if post.review_state != "APPROVED":
        raise ValueError("Najpierw zatwierdź treść w Review.")
    policy = db.get(ProfilePolicy, post.profile_id)
    if operation != "CANCEL" and (not policy or not policy.publishing_enabled):
        raise ValueError("Publikowanie jest wyłączone dla tego profilu.")
    if operation in {"RESCHEDULE", "PUBLISH_NOW", "CANCEL"} and row.state != "REMOTE_SCHEDULED":
        raise ValueError("Operacja wymaga potwierdzonego zaplanowanego obiektu Meta.")
    if operation in {"SCHEDULE", "PUBLISH"} and (row.remote_id or row.state == "PUBLISHED"):
        raise ValueError("Post ma już obiekt Meta. Użyj zmiany terminu lub synchronizacji.")
    account = _account(post, row)
    epoch = None
    if operation in {"SCHEDULE", "RESCHEDULE"}:
        from .meta_scheduling import _epoch
        epoch = _epoch(db, post, new_time or post.publish_at)
        row.intended_at = datetime.fromtimestamp(epoch, timezone.utc).replace(tzinfo=None)
        zone = ZoneInfo(policy.audience_timezone or policy.timezone)
        post.publish_at = datetime.fromtimestamp(epoch, zone).replace(tzinfo=None)
    image_path = ""
    if operation in {"SCHEDULE", "PUBLISH"}:
        links = sorted(post.asset_links, key=lambda x: x.position)
        if len(links) > 1 or any(x.asset.media_type != "image" for x in links):
            raise ValueError("Facebook: wybierz tekst lub jedno zdjęcie.")
        if links:
            image_path = links[0].asset.path
            if image_path.startswith("drive:"):
                image_path = str(google_drive_api.download_file(image_path[6:]))
            if not Path(image_path).is_file():
                raise ValueError("Brak lokalnego pliku zdjęcia.")
    key = _claim(db, row, operation, {"caption": post.caption, "asset_path": image_path,
                 "epoch": epoch, "account_id": row.account_id, "connection_id": row.connection_id})

    if operation in {"RESCHEDULE", "PUBLISH_NOW", "CANCEL"}:
        # A local scheduled mirror can be stale: do not delete a post that
        # Business Suite has already published. Read under the same claim and
        # pinned credentials before mutating the existing object.
        try:
            with meta_api.bound_account(post.profile_id, account):
                _read(db, post, row)
        except Exception:
            row.state = "UNKNOWN"
            row.error = "Nie można potwierdzić stanu przed zmianą. Synchronizuj Meta; działanie nie zostało wysłane."
            _finish(db, post, row, key, operation)
            raise RuntimeError(row.error) from None
        if row.state == "PUBLISHED":
            result = _finish(db, post, row, key, operation,
                             {"mutation_sent": False, "reason": "already_published"})
            if operation == "PUBLISH_NOW":
                return result
            raise ValueError("Meta już opublikowało ten post. Nie wysłano zmiany ani usunięcia.")

    def remember(remote_id):
        row.remote_id = remote_id
        _event(db, row, key, operation, "REMOTE_ID_RECEIVED", {"remote_id": remote_id})
        db.commit()  # Save before any readback that might fail.

    try:
        with meta_api.bound_account(post.profile_id, account):
            if operation == "SCHEDULE":
                result = meta_api.schedule_facebook_page_post(post.caption, epoch,
                    profile_id=post.profile_id, image_path=image_path, on_created=remember)
                if not row.remote_id:
                    remember(result["remote_post_id"])
            elif operation == "RESCHEDULE":
                meta_api.update_facebook_page_schedule(post.profile_id, row.remote_id, epoch)
            elif operation == "PUBLISH_NOW":
                meta_api.publish_scheduled_facebook_now(post.profile_id, row.remote_id)
            elif operation == "CANCEL":
                meta_api.delete_scheduled_facebook_post(post.profile_id, row.remote_id)
                row.state, row.confirmed_at, row.intended_at = "CANCELLED", None, None
                row.reconciled_at, row.error = datetime.utcnow(), ""
                return _finish(db, post, row, key, operation, {"deleted": True, "remote_id": row.remote_id})
            elif operation == "PUBLISH":
                result = (meta_api.publish_facebook_local_photo(image_path, post.caption, profile_id=post.profile_id)
                          if image_path else meta_api.publish_facebook_text(post.caption, profile_id=post.profile_id))
                remote = str(result.get("post_id") or result.get("id") or "")
                if not remote:
                    raise RuntimeError("Missing publication ID")
                remember(remote)
            else:
                raise ValueError("Unknown operation")
            _read(db, post, row)
            if epoch and (row.state != "REMOTE_SCHEDULED" or abs(row.confirmed_at.replace(tzinfo=timezone.utc).timestamp() - epoch) > 60):
                raise RuntimeError("Schedule mismatch")
            if operation in {"PUBLISH", "PUBLISH_NOW"} and row.state != "PUBLISHED":
                raise RuntimeError("Publication not confirmed")
    except Exception:
        row.state = "UNKNOWN"
        row.error = "Wynik Meta niepotwierdzony. Synchronizuj ten obiekt; nie twórz ponownie ani nie ponawiaj wysyłki."
        _finish(db, post, row, key, operation)
        raise RuntimeError(row.error) from None
    return _finish(db, post, row, key, operation)


def schedule(db, post, at=None):
    row = ensure(db, post)
    return operate(db, post, "RESCHEDULE" if row.state == "REMOTE_SCHEDULED" else "SCHEDULE", at)


def cancel_local(db, post):
    row = ensure(db, post)
    legacy = db.scalar(select(PublicationAttempt).where(
        PublicationAttempt.post_id == post.id,
        PublicationAttempt.platform == "facebook",
    ))
    if legacy and legacy.status in {"UNKNOWN", "REMOTE_CALL_STARTED", "REMOTE_SCHEDULED", "SUCCEEDED", "STAGING"}:
        raise ValueError("Historyczna próba Meta wymaga synchronizacji; anulowanie lokalne jest zablokowane.")
    if row.state in BLOCKED or row.remote_id or row.state == "PUBLISHED":
        raise ValueError("Obiekt Meta wymaga anulowania lub synchronizacji w Meta.")
    row.state, row.intended_at = "CANCELLED", None
    post.publish_at = None
    _event(db, row, uuid.uuid4().hex, "CANCEL", "CANCELLED", {"local_only": True})
    _project(db, post, row)
    db.commit()
    return {"post_id": post.id, "status": post.status, "cancelled": True}


def discover_profile(db: Session, profile_id: str, limit: int = 100) -> dict:
    """Import scheduled Facebook objects created outside Content OS as read-only mirrors."""
    account = account_config.provider_connection_account(
        profile_id, "meta", required_capability="publish"
    )
    if not account.get("access_token") or not account.get("page_id") or not account.get("connection_id"):
        return {"profile_id": profile_id, "checked": 0, "created": 0, "existing": 0, "problems": 0}

    try:
        with meta_api.bound_account(profile_id, account):
            rows = meta_api.scheduled_page_posts(profile_id)
    except Exception:
        return {"profile_id": profile_id, "checked": 0, "created": 0, "existing": 0, "problems": 1}

    policy = db.get(ProfilePolicy, profile_id)
    zone = ZoneInfo((policy.audience_timezone or policy.timezone) if policy else "Europe/Warsaw")
    created = existing = problems = 0
    checked = 0

    for item in rows[:max(1, min(limit, 200))]:
        if not isinstance(item, dict) or item.get("is_published") is not False:
            continue
        remote_id = str(item.get("id") or "").strip()
        if not remote_id:
            continue
        checked += 1

        known = db.scalar(select(PostDistribution).where(
            PostDistribution.profile_id == profile_id,
            PostDistribution.platform == "facebook",
            PostDistribution.remote_id == remote_id,
        ))
        if known:
            existing += 1
            continue

        try:
            epoch = int(float(item.get("scheduled_publish_time")))
        except (TypeError, ValueError):
            problems += 1
            continue

        confirmed_utc = datetime.fromtimestamp(epoch, timezone.utc).replace(tzinfo=None)
        publish_local = datetime.fromtimestamp(epoch, zone).replace(tzinfo=None)
        caption = str(item.get("message") or "")
        post = Post(
            profile_id=profile_id,
            title=(caption.strip()[:70] or "Facebook · zaplanowany poza Content OS"),
            format="post",
            category="external_meta",
            content_tier="STANDARD",
            caption=caption,
            platforms='["facebook"]',
            status="SCHEDULED",
            review_state="APPROVED",
            publish_at=publish_local,
            external_id=remote_id,
        )
        db.add(post)
        db.flush()

        distribution = PostDistribution(
            post_id=post.id,
            profile_id=profile_id,
            platform="facebook",
            connection_id=account["connection_id"],
            account_id=account["page_id"],
            remote_id=remote_id,
            state="REMOTE_SCHEDULED",
            intended_at=confirmed_utc,
            confirmed_at=confirmed_utc,
            permalink=str(item.get("permalink_url") or ""),
            reconciled_at=datetime.utcnow(),
            error="",
        )
        db.add(distribution)
        db.flush()
        _event(
            db, distribution, uuid.uuid4().hex, "RECONCILE", "REMOTE_SCHEDULED",
            {"discovered_external": True, "remote_id": remote_id, "scheduled_epoch": epoch},
        )
        created += 1

    db.commit()
    return {
        "profile_id": profile_id,
        "checked": checked,
        "created": created,
        "existing": existing,
        "problems": problems,
    }


def reconcile_profile(db: Session, profile_id: str, limit: int = 100) -> dict:
    """Refresh known remote Facebook distributions without requiring an operator button."""
    rows = db.scalars(
        select(PostDistribution).where(
            PostDistribution.profile_id == profile_id,
            PostDistribution.platform == "facebook",
            PostDistribution.remote_id != "",
            PostDistribution.state.in_(["REMOTE_SCHEDULED", "UNKNOWN"]),
        ).order_by(PostDistribution.id.asc()).limit(max(1, min(limit, 200)))
    ).all()

    # Published rows are normally stable, but a stale local mirror can survive
    # after provider deletion/permission loss. Re-verify a small rotating sample
    # so PUBLISHED is not trusted forever.
    published_probe = db.scalars(
        select(PostDistribution).where(
            PostDistribution.profile_id == profile_id,
            PostDistribution.platform == "facebook",
            PostDistribution.remote_id != "",
            PostDistribution.state == "PUBLISHED",
        ).order_by(
            PostDistribution.reconciled_at.asc(),
            PostDistribution.id.asc(),
        ).limit(10)
    ).all()
    known_ids = {row.id for row in rows}
    rows.extend(row for row in published_probe if row.id not in known_ids)
    checked = updated = problems = 0
    results = []
    for row in rows:
        post = db.get(Post, row.post_id)
        if not post:
            continue
        checked += 1
        before = (row.state, row.confirmed_at, row.remote_id)
        try:
            result = reconcile(db, post)
            after_row = get(db, post)
            after = (after_row.state, after_row.confirmed_at, after_row.remote_id) if after_row else before
            if after != before:
                updated += 1
            results.append({"post_id": post.id, "ok": bool(result.get("ok")), "state": result["distribution"]["state"]})
        except Exception:
            db.rollback()
            problems += 1
            results.append({"post_id": post.id, "ok": False, "state": "UNKNOWN"})
    return {"profile_id": profile_id, "checked": checked, "updated": updated, "problems": problems, "items": results}


def reconcile_known(db: Session, profile_limit: int = 25, per_profile_limit: int = 100) -> dict:
    """Discover and reconcile Facebook schedules independently from local autopublish."""
    known_profile_ids = db.scalars(
        select(PostDistribution.profile_id).where(
            PostDistribution.platform == "facebook",
            PostDistribution.state.in_(["REMOTE_SCHEDULED", "UNKNOWN"]),
        ).distinct().order_by(PostDistribution.profile_id.asc()).limit(max(1, min(profile_limit, 100)))
    ).all()
    policy_profile_ids = db.scalars(
        select(ProfilePolicy.profile_id).where(ProfilePolicy.publishing_enabled.is_(True))
        .order_by(ProfilePolicy.profile_id.asc()).limit(max(1, min(profile_limit, 100)))
    ).all()
    profile_ids = list(dict.fromkeys([*known_profile_ids, *policy_profile_ids]))[:max(1, min(profile_limit, 100))]

    profiles = []
    checked = updated = problems = created = existing = 0
    for profile_id in profile_ids:
        discovered = discover_profile(db, profile_id, per_profile_limit)
        result = reconcile_profile(db, profile_id, per_profile_limit)
        combined = {"profile_id": profile_id, "discovery": discovered, "reconcile": result}
        profiles.append(combined)
        checked += int(result.get("checked") or 0)
        updated += int(result.get("updated") or 0)
        problems += int(result.get("problems") or 0) + int(discovered.get("problems") or 0)
        created += int(discovered.get("created") or 0)
        existing += int(discovered.get("existing") or 0)
    return {
        "profiles": profiles,
        "profile_count": len(profiles),
        "checked": checked,
        "updated": updated,
        "created": created,
        "existing": existing,
        "problems": problems,
    }


def recover_interrupted(db):
    rows = db.scalars(select(PostDistribution).where(PostDistribution.state == "PUBLISHING")).all()
    for row in rows:
        row.state = "UNKNOWN"
        row.error = "Przerwano operację. Synchronizuj Meta przed kolejnym działaniem."
        _event(db, row, uuid.uuid4().hex, "RECOVER", "UNKNOWN", {"reason": "restart"})
        _project(db, db.get(Post, row.post_id), row)
    db.commit()
