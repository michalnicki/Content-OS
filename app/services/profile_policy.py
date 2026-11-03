from __future__ import annotations
import json
from sqlalchemy.orm import Session
from ..models import ProfilePolicy

DEFAULT_ALLOWED=["photo","carousel"]


def ensure(db:Session,profile_id:str)->ProfilePolicy:
    row=db.get(ProfilePolicy,profile_id)
    if row:
        return row
    row=ProfilePolicy(
        profile_id=profile_id,
        primary_platform="instagram",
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
            "primary_platform":"instagram","allowed_formats":list(DEFAULT_ALLOWED),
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
