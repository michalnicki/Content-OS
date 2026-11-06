from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ProfilePolicy, ProviderConnection, ProviderConnectionStatus
from .account_config import platform_account

DEFAULT_ALLOWED=["photo","carousel"]


def ensure(db:Session,profile_id:str)->ProfilePolicy:
    row=db.get(ProfilePolicy,profile_id)
    if row:
        return row
    row=ProfilePolicy(
        profile_id=profile_id,
        primary_platform="",
        allowed_formats_json=json.dumps(DEFAULT_ALLOWED),
        generation_mode="existing_media",
        generation_template_id="",
        region="PL",language="pl",timezone="Europe/Warsaw",
        operator_timezone="Europe/Warsaw",audience_timezone="Europe/Warsaw",
        autonomy_enabled=False,analytics_enabled=True,publishing_enabled=False,daily_post_cap=3,
    )
    db.add(row);db.commit();db.refresh(row)
    return row

def get(db:Session,profile_id:str)->ProfilePolicy|None:
    return db.get(ProfilePolicy,profile_id)

def allowed_formats(db:Session,profile_id:str)->list[str]:
    policy=get(db,profile_id)
    if not policy:
        return list(DEFAULT_ALLOWED)
    try:
        values=json.loads(policy.allowed_formats_json or "[]")
    except Exception:
        values=[]
    allowed=[str(x).strip().lower() for x in values if str(x).strip().lower() in {"photo","carousel","reel","text"}]
    return allowed or list(DEFAULT_ALLOWED)

def as_dict(policy:ProfilePolicy|None)->dict:
    if not policy:
        return {
            "primary_platform":"","allowed_formats":list(DEFAULT_ALLOWED),
            "generation_mode":"existing_media","generation_template_id":"","region":"PL","language":"pl",
            "timezone":"Europe/Warsaw","operator_timezone":"Europe/Warsaw","audience_timezone":"Europe/Warsaw","autonomy_enabled":False,
            "analytics_enabled":True,"publishing_enabled":False,"daily_post_cap":3,
        }
    return {
        "profile_id":policy.profile_id,
        "primary_platform":policy.primary_platform,
        "allowed_formats":allowed_formats_from_policy(policy),
        "generation_mode":policy.generation_mode,
        "generation_template_id":policy.generation_template_id or "",
        "region":policy.region,
        "language":policy.language,
        "timezone":policy.timezone,
        "operator_timezone":policy.operator_timezone or policy.timezone,
        "audience_timezone":policy.audience_timezone or policy.timezone,
        "autonomy_enabled":policy.autonomy_enabled,
        "analytics_enabled":policy.analytics_enabled,
        "publishing_enabled":policy.publishing_enabled,
        "daily_post_cap":policy.daily_post_cap,
    }

def allowed_formats_from_policy(policy:ProfilePolicy)->list[str]:
    try:
        values=json.loads(policy.allowed_formats_json or "[]")
    except Exception:
        values=[]
    allowed=[str(x).strip().lower() for x in values if str(x).strip().lower() in {"photo","carousel","reel","text"}]
    return allowed or list(DEFAULT_ALLOWED)


def connected_publish_platforms(db: Session, profile_id: str) -> list[str]:
    """Return only publish destinations that are actually connected/configured for the profile."""
    platforms: set[str] = set()

    # Legacy/local account config remains supported until real provider OAuth fully replaces it.
    meta = platform_account(profile_id, "meta")
    meta_token = str(meta.get("access_token") or "").strip()
    if meta_token and str(meta.get("page_id") or "").strip():
        platforms.add("facebook")
    if meta_token and str(meta.get("ig_user_id") or "").strip():
        platforms.add("instagram")

    tiktok = platform_account(profile_id, "tiktok")
    if str(tiktok.get("access_token") or "").strip():
        platforms.add("tiktok")

    rows = db.scalars(select(ProviderConnection).where(
        ProviderConnection.profile_id == profile_id,
        ProviderConnection.connection_type == "social",
        ProviderConnection.status == ProviderConnectionStatus.CONNECTED.value,
    )).all()
    for row in rows:
        try:
            capabilities = json.loads(row.capabilities_json or "[]")
        except Exception:
            capabilities = []
        if "publish" not in capabilities:
            continue
        provider = str(row.provider or "").strip().lower()
        if provider in {"facebook", "instagram", "tiktok"}:
            platforms.add(provider)
            continue
        # Future real Meta adapters may expose discovered destinations in metadata.
        try:
            metadata = json.loads(row.metadata_json or "{}")
        except Exception:
            metadata = {}
        for key in ("destinations", "platforms"):
            values = metadata.get(key) or []
            if isinstance(values, str):
                values = [values]
            for value in values:
                value = str(value).strip().lower()
                if value in {"facebook", "instagram", "tiktok"}:
                    platforms.add(value)
    return sorted(platforms)


def effective_primary_platform(db: Session, profile_id: str) -> str:
    """Never invent a primary channel.

    One connected publish destination becomes primary automatically.
    With multiple destinations, an explicit saved choice is respected only if it is connected.
    Otherwise primary remains unset until the user chooses.
    """
    connected = connected_publish_platforms(db, profile_id)
    policy = get(db, profile_id)
    explicit = str(policy.primary_platform or "").strip().lower() if policy else ""
    if explicit and explicit in connected:
        return explicit
    if len(connected) == 1:
        return connected[0]
    return ""


def as_dict_for_profile(db: Session, policy: ProfilePolicy | None) -> dict:
    data = as_dict(policy)
    if not policy:
        return data
    data["primary_platform"] = effective_primary_platform(db, policy.profile_id)
    return data
