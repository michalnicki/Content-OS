from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.models import EditorialSlot, ReviewOption
from app.services import review_service


def test_regenerate_copy_keeps_source_and_creates_new_variant_for_same_assets():
    db = Mock()
    source = SimpleNamespace(
        id=7, slot_id=11, profile_id="michal", option_no=1, status="READY",
        asset_ids_json="[101]", caption="Pierwszy opis", rationale="Original", score=0.9,
    )
    slot = SimpleNamespace(id=11, profile_id="michal", post_id=None)
    created = SimpleNamespace(
        id=99, slot_id=11, profile_id="michal", option_no=2, status="COPY_PENDING",
        asset_ids_json="[101]", caption="", rationale="", score=0.9,
    )

    def get(model, identifier):
        # ReviewOption construction is patched below, so key the mocked DB
        # lookup by identifier instead of class identity.
        if identifier == 7:
            return source
        if model is EditorialSlot and identifier == 11:
            return slot
        if identifier == 99:
            return created
        return None

    db.get.side_effect = get
    db.scalar.side_effect = [1, 1]  # sibling count, max option_no

    def write_copy(_db, _slot):
        created.caption = "Drugi, niezależny opis"
        created.status = "READY"
        return {"slot_id": 11, "updated": 1, "option_ids": [99]}

    with patch("app.services.review_service.ReviewOption", return_value=created), \
         patch("app.services.review_service.copy_agent.write_slot_copy", side_effect=write_copy):
        result = review_service.regenerate_copy(db, 7)

    assert source.caption == "Pierwszy opis"
    assert source.status == "READY"
    assert created.asset_ids_json == source.asset_ids_json
    assert created.caption == "Drugi, niezależny opis"
    assert created.status == "READY"
    assert result["source_option_id"] == 7
    assert result["option_id"] == 99
    assert result["option_no"] == 2
