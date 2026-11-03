import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    Profile, ProfilePolicy, ProviderConnection, ProviderConnectionStatus, Workspace
)
from app.services import profile_policy


def make_db():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, future=True)
    return Session()


def add_profile(db):
    db.add(Workspace(id="w1", name="Test", slug="test", kind="customer"))
    db.add(Profile(
        id="food", workspace_id="w1", name="Kulinarny",
        profile_type="media_brand", description="food", media_folder="",
    ))
    db.add(ProfilePolicy(
        profile_id="food", primary_platform="",
        allowed_formats_json=json.dumps(["photo", "carousel", "reel"]),
        generation_mode="existing_media",
    ))
    db.commit()


def connect(db, provider):
    db.add(ProviderConnection(
        workspace_id="w1",
        profile_id="food",
        provider=provider,
        connection_type="social",
        status=ProviderConnectionStatus.CONNECTED.value,
        external_account_id=f"{provider}-1",
        capabilities_json=json.dumps(["publish", "analytics"]),
    ))
    db.commit()


def test_primary_platform_is_never_invented():
    db = make_db()
    add_profile(db)

    assert profile_policy.effective_primary_platform(db, "food") == ""

    connect(db, "facebook")
    assert profile_policy.effective_primary_platform(db, "food") == "facebook"

    connect(db, "instagram")
    assert profile_policy.effective_primary_platform(db, "food") == ""

    policy = db.get(ProfilePolicy, "food")
    policy.primary_platform = "facebook"
    db.commit()
    assert profile_policy.effective_primary_platform(db, "food") == "facebook"

    policy.primary_platform = "tiktok"
    db.commit()
    assert profile_policy.effective_primary_platform(db, "food") == ""
