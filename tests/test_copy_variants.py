import json
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import BrandKit, EditorialSlot, Profile, ProfilePolicy, ReviewOption
from app.services import copy_agent


def make_db():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_copy_agent_uses_brand_voice_platform_and_multiple_variants(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_PLANNER_MODEL", "content-os-planner")
    db = make_db()
    db.add(Profile(id="brand", name="Brand", profile_type="brand", description="Premium automotive", tone_prompt="Direct"))
    db.add(ProfilePolicy(profile_id="brand", primary_platform="facebook", language="pl", region="PL"))
    db.add(BrandKit(profile_id="brand", category="Automotive", tagline="Drive better", brand_voice="Premium, konkretnie, bez krzykliwych CTA."))
    db.commit()

    slot = EditorialSlot(
        session_id=1,
        profile_id="brand",
        slot_key="copy-test",
        status="COPY_PENDING",
        scheduled_for=__import__("datetime").datetime.utcnow(),
        theme="Nocny samochód",
        format="photo",
        platform="facebook",
        objective="reach",
        content_tier="STANDARD",
        creative_brief_json="{}",
        research_refs_json="[]",
    )
    db.add(slot)
    db.flush()
    options = []
    for no in (1, 2, 3):
        option = ReviewOption(
            slot_id=slot.id,
            profile_id="brand",
            option_no=no,
            status="COPY_PENDING",
            asset_ids_json="[]",
        )
        db.add(option)
        options.append(option)
    db.commit()

    response = {
        "choices": [{"message": {"content": json.dumps({
            "items": [
                {"option_id": options[0].id, "caption": "Wariant A", "rationale": "A"},
                {"option_id": options[1].id, "caption": "Wariant B", "rationale": "B"},
                {"option_id": options[2].id, "caption": "Wariant C", "rationale": "C"},
            ]
        }, ensure_ascii=False)}}]
    }

    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return response

    with patch("app.services.copy_agent.httpx.post", return_value=FakeResponse()) as post:
        result = copy_agent.write_slot_copy(db, slot)

    assert result["updated"] == 3
    payload = post.call_args.kwargs["json"]
    user = json.loads(payload["messages"][1]["content"])
    assert user["profile"]["brand_voice"] == "Premium, konkretnie, bez krzykliwych CTA."
    assert user["slot"]["platform"] == "facebook"
    assert len(user["options"]) == 3

    rows = db.scalars(select(ReviewOption).where(ReviewOption.slot_id == slot.id).order_by(ReviewOption.option_no)).all()
    assert [row.caption for row in rows] == ["Wariant A", "Wariant B", "Wariant C"]
    assert all(row.status == "READY" for row in rows)
