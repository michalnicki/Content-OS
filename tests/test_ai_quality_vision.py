from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from app.services import ai_quality


class _Response:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "output": [
                {
                    "type": "message",
                    "content": (
                        '{"subject":"pizza","tags":["pizza","food","restaurant"],'
                        '"composition_score":80,"aesthetic_score":82,'
                        '"publishability_score":85,"issues":[],'
                        '"suggested_formats":["photo"]}'
                    ),
                }
            ]
        }


def test_vision_quality_uses_native_text_image_schema(monkeypatch):
    monkeypatch.setenv("CONTENT_OS_VISION_MODEL", "qwen/qwen3.5-9b")
    monkeypatch.setenv("CONTENT_OS_VISION_BASE_URL", "http://127.0.0.1:1234/v1")
    monkeypatch.delenv("LM_STUDIO_NATIVE_BASE_URL", raising=False)

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "image.jpg"
        Image.new("RGB", (1200, 800), "white").save(path)

        with patch("app.services.ai_quality.httpx.post", return_value=_Response()) as post:
            result = ai_quality.vision_quality(path, "restaurant")

    assert result["subject"] == "pizza"
    args, kwargs = post.call_args
    assert args[0] == "http://127.0.0.1:1234/api/v1/chat"
    payload = kwargs["json"]
    assert payload["reasoning"] == "off"
    assert payload["input"][0]["type"] == "text"
    assert payload["input"][0]["content"]
    assert payload["input"][1]["type"] == "image"
    assert payload["input"][1]["data_url"].startswith("data:image/jpeg;base64,")
    assert all(item["type"] in {"text", "image"} for item in payload["input"])
