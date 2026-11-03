from datetime import datetime, timedelta
import json
import os
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Profile, ProfilePolicy, Post
from .preview_fixtures import seed_preview_fixtures
from .services.tenancy import DEFAULT_WORKSPACE_ID, ensure_default_tenant

PROFILE_DATA = [
    dict(
        id="michal", name="Michał", profile_type="personal_brand",
        description="Portfolio, praca, lifestyle, foto/wideo.", media_folder="michal/inbox",
        tone_prompt="Naturalnie, konkretnie, bez korporacyjnego tonu i bez influencerowych banałów."
    ),
    dict(
        id="modelka", name="Modelka AI", profile_type="ai_creator",
        description="AI creator profile z własnym pipeline generacji.", media_folder="modelka/inbox",
        tone_prompt="Oddzielny profil i strategia. SFW feed, zgodnie z konfiguracją projektu."
    ),
    dict(
        id="kulinarny", name="Kulinarny", profile_type="media_brand",
        description="Jedzenie, przepisy, zdjęcia i krótkie materiały kulinarne.", media_folder="kulinarny/inbox",
        tone_prompt="Apetyt, konkret, bez udawania restauracyjnego krytyka."
    ),
    dict(
        id="publicystyka", name="Publicystyka", profile_type="media_brand",
        description="Profil opiniotwórczy/publicystyczny.", media_folder="publicystyka/inbox",
        tone_prompt="Argumentacyjnie, rzeczowo, wyraźne rozdzielenie faktów od opinii."
    ),
]

PROFILE_POLICIES = {
    "michal": dict(
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel","reel"]),
        generation_mode="existing_media",
        region="PL", language="pl", timezone="Europe/Warsaw",
        operator_timezone="Europe/Warsaw", audience_timezone="Europe/Warsaw",
        autonomy_enabled=True, analytics_enabled=True, publishing_enabled=False, daily_post_cap=3
    ),
    "modelka": dict(
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel","reel"]),
        generation_mode="fixed_comfy_workflow",
        region="US", language="en", timezone="America/New_York",
        operator_timezone="Europe/Warsaw", audience_timezone="America/New_York",
        autonomy_enabled=True, analytics_enabled=True, publishing_enabled=False, daily_post_cap=3
    ),
    "kulinarny": dict(
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel","reel"]),
        generation_mode="comfy_template",
        generation_template_id="",
        region="PL", language="pl", timezone="Europe/Warsaw",
        operator_timezone="Europe/Warsaw", audience_timezone="Europe/Warsaw",
        autonomy_enabled=False, analytics_enabled=True, publishing_enabled=True, daily_post_cap=3
    ),
    "publicystyka": dict(
        primary_platform="instagram",
        allowed_formats_json=json.dumps(["photo","carousel"]),
        generation_mode="existing_media",
        region="PL", language="pl", timezone="Europe/Warsaw",
        operator_timezone="Europe/Warsaw", audience_timezone="Europe/Warsaw",
        autonomy_enabled=False, analytics_enabled=True, publishing_enabled=False, daily_post_cap=3
    ),
}

def seed(db: Session):
    ensure_default_tenant(db)
    db.commit()
    existing = set(db.scalars(select(Profile.id)).all())
    for data in PROFILE_DATA:
        if data["id"] not in existing:
            db.add(Profile(workspace_id=DEFAULT_WORKSPACE_ID, **data))
    db.commit()

    for profile_id, policy in PROFILE_POLICIES.items():
        if db.get(Profile, profile_id) and not db.get(ProfilePolicy, profile_id):
            db.add(ProfilePolicy(profile_id=profile_id, **policy))
    db.commit()

    demo_enabled=os.getenv("CONTENT_OS_SEED_DEMO_DATA","").strip().lower() in {"1","true","yes"}
    if demo_enabled and not db.scalar(select(Post.id).limit(1)):
        now = datetime.now()
        db.add_all([
            Post(profile_id="michal", title="Mustang", format="carousel", category="automotive", caption="Pierwsza propozycja posta do akceptacji.", platforms=json.dumps(["instagram"]), status="WAITING_FOR_HUMAN", publish_at=now + timedelta(days=2)),
            Post(profile_id="michal", title="BTS produkcji", format="reel", category="BTS", caption="Materiał BTS czeka na decyzję.", platforms=json.dumps(["instagram", "facebook"]), status="APPROVED", publish_at=now + timedelta(days=4)),
            Post(profile_id="kulinarny", title="Makaron", format="carousel", category="recipe", caption="Testowy wpis kulinarny.", platforms=json.dumps(["facebook"]), status="WAITING_FOR_HUMAN", publish_at=now + timedelta(days=3)),
        ])
        db.commit()

    # This is independently gated from the legacy local demo switch and is safe for Render.
    seed_preview_fixtures(db)
