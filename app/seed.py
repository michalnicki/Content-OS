from datetime import datetime, timedelta
import json
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Profile, Post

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

def seed(db: Session):
    existing = set(db.scalars(select(Profile.id)).all())
    for data in PROFILE_DATA:
        if data["id"] not in existing:
            db.add(Profile(**data))
    db.commit()

    if not db.scalar(select(Post.id).limit(1)):
        now = datetime.now()
        db.add_all([
            Post(profile_id="michal", title="Mustang", format="carousel", category="automotive", caption="Pierwsza propozycja posta do akceptacji.", platforms=json.dumps(["instagram"]), status="WAITING_FOR_HUMAN", publish_at=now + timedelta(days=2)),
            Post(profile_id="michal", title="BTS produkcji", format="reel", category="BTS", caption="Materiał BTS czeka na decyzję.", platforms=json.dumps(["instagram", "facebook"]), status="APPROVED", publish_at=now + timedelta(days=4)),
            Post(profile_id="kulinarny", title="Makaron", format="carousel", category="recipe", caption="Testowy wpis kulinarny.", platforms=json.dumps(["facebook"]), status="WAITING_FOR_HUMAN", publish_at=now + timedelta(days=3)),
        ])
        db.commit()
