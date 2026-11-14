"""Brand Copy produces editable options without carrying previous prompts/jobs."""
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.models import Profile, ProfilePolicy, BrandKit
from app.services import manual_copy


def test_copy_suggestions_are_current_profile_only(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_PLANNER_MODEL", "local-model")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    db = Mock()
    def read(model, identifier):
        assert identifier == "cooking"
        if model is Profile:
            return SimpleNamespace(name="Warsztat Smaków", description="Kulinarne treści", tone_prompt="Naturalnie")
        if model is BrandKit:
            return SimpleNamespace(brand_voice="Prosto i smacznie", category="Gastronomia", tagline="Smak")
        if model is ProfilePolicy:
            return SimpleNamespace(language="pl")
    db.get.side_effect = read
    class Response:
        def raise_for_status(self):pass
        def json(self):
            return {"output":[{"type":"message","content":json.dumps({"options":[
                {"caption":"Alpy zimą: wariant A","angle":"krótko"},
                {"caption":"Alpy zimą: wariant B","angle":"story"},
                {"caption":"Alpy zimą: wariant C","angle":"konkret"}
            ]})}]}
    with patch("app.services.manual_copy.httpx.post", return_value=Response()) as post:
        result = manual_copy.suggest(db,"cooking","Fotorealistyczne Alpy zimą","")
    assert len(result["options"])==3
    call = post.call_args
    assert call.args[0]=="http://127.0.0.1:1234/api/v1/chat"
    request = call.kwargs["json"]
    assert request["reasoning"]=="off"
    assert request["store"] is False
    assert request["context_length"]==8192
    current = request["input"]
    assert "Fotorealistyczne Alpy zimą" in current
    assert "Prosto i smacznie" in current
    assert "okładka albumu" not in current


def test_bad_model_json_is_not_returned_as_usable_copy():
    with pytest.raises(ValueError):
        manual_copy._parse_reply('{"options": [{"caption": "one"}]}')
    with pytest.raises(ValueError):
        manual_copy._parse_reply('{"options": [{"caption": ""},{"caption":"B"},{"caption":"C"}]}')



def test_copy_reuses_existing_vision_without_reanalyzing(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_PLANNER_MODEL", "local-model")
    db = Mock()
    asset = SimpleNamespace(
        id=9, profile_id="cooking", media_type="image", filename="hotdog.jpg",
        tags=json.dumps({"vision":{
            "subject":"Parujący hot dog z musztardą",
            "tags":["hot dog","musztarda","zbliżenie"],
            "issues":[]
        }}),
        ai_score=86,
    )
    def read(model, identifier):
        if model is Profile:
            return SimpleNamespace(name="Warsztat Smaków", description="Restauracja", tone_prompt="Naturalnie")
        if model is BrandKit:
            return SimpleNamespace(brand_voice="Ciepło i konkretnie", category="Gastronomia", tagline="Smak")
        if model is ProfilePolicy:
            return SimpleNamespace(language="pl")
        if model.__name__ == "Asset":
            return asset
        return None
    db.get.side_effect=read
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"output":[{"type":"message","content":json.dumps({"options":[
                {"caption":"A","angle":"produkt"},
                {"caption":"B","angle":"klimat"},
                {"caption":"C","angle":"apetyt"}
            ]})}]}
    with patch("app.services.manual_copy.ai_quality.assess") as vision, \
         patch("app.services.manual_copy.httpx.post", return_value=Response()) as post:
        result=manual_copy.suggest(db,"cooking","",asset_id=9)
    vision.assert_not_called()
    payload=post.call_args.kwargs["json"]["input"]
    assert "Parujący hot dog z musztardą" in payload
    assert "hot dog" in payload
    assert result["visual_context"]["asset_id"]==9

def test_copy_can_be_generated_from_selected_image_vision(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_PLANNER_MODEL", "local-model")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    db = Mock()
    asset = SimpleNamespace(
        id=7, profile_id="cooking", media_type="image", filename="pizza.jpg",
        tags="{}", ai_score=None,
    )
    def read(model, identifier):
        if model is Profile:
            return SimpleNamespace(name="Warsztat Smaków", description="Restauracja włoska", tone_prompt="Naturalnie")
        if model is BrandKit:
            return SimpleNamespace(brand_voice="Ciepło i konkretnie", category="Gastronomia", tagline="Smak")
        if model is ProfilePolicy:
            return SimpleNamespace(language="pl")
        if model.__name__ == "Asset":
            assert identifier == 7
            return asset
        return None
    db.get.side_effect = read
    assessed = {
        "overall_score": 88.0,
        "vision": {
            "subject": "Pizza capricciosa na talerzu obok szklanki soku pomarańczowego",
            "tags": ["pizza", "włoska kuchnia", "sok pomarańczowy"],
            "issues": [],
        },
    }
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"output":[{"type":"message","content":json.dumps({"options":[
                {"caption":"Wariant A","angle":"produkt"},
                {"caption":"Wariant B","angle":"klimat"},
                {"caption":"Wariant C","angle":"apetyt"}
            ]})}]}
    with patch("app.services.manual_copy.ai_quality.assess", return_value=assessed) as vision,          patch("app.services.manual_copy.ai_quality.merge_quality_tags", return_value='{"vision":{"subject":"pizza"}}'),          patch("app.services.manual_copy.httpx.post", return_value=Response()) as post:
        result = manual_copy.suggest(db, "cooking", "", "", asset_id=7)
    vision.assert_called_once()
    request = post.call_args.kwargs["json"]
    payload = request["input"]
    assert "Pizza capricciosa" in payload
    assert "soku pomarańczowego" in payload
    assert result["visual_context"]["asset_id"] == 7
    db.commit.assert_called()
