"""On-demand brand-aware copy suggestions for a manually composed post.

No chat history, previous jobs or previous asset prompts are included.
AI text is never published or persisted until the editor explicitly chooses it.
"""
from __future__ import annotations

import json
import os

import httpx
from sqlalchemy.orm import Session

from ..models import Asset, BrandKit, Profile, ProfilePolicy
from . import ai_quality, openai_copy


SYSTEM_PROMPT = (
    "Write exactly 3 distinct, short, natural Facebook post captions for the "
    "specified brand. Respond ONLY with a JSON object with key 'options', an array "
    "of 3 objects containing 'caption' and 'angle'. Do not invent facts, "
    "discounts, ingredients, people, dates or locations not supplied. "
    "Keep the requested language and brand voice. No explanation, no Markdown."
)


def _parse_reply(raw: str) -> list[dict]:
    text = str(raw or "").strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        text = text.split("\n", 1)[-1].rsplit(fence, 1)[0].strip()
    result = json.loads(text)
    rows = result.get("options") if isinstance(result, dict) else None
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("AI Copy nie zwróciło trzech wariantów.")
    output = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Nieprawidłowy format wariantu AI Copy.")
        caption = str(row.get("caption") or "").strip()[:5000]
        angle = str(row.get("angle") or "").strip()[:120]
        if not caption:
            raise ValueError("AI Copy zwróciło pusty wariant.")
        output.append({"caption": caption, "angle": angle})
    return output


def suggest(db: Session, profile_id: str, topic: str, existing_copy: str = "", asset_id: int | None = None) -> dict:
    profile = db.get(Profile, profile_id)
    if not profile:
        raise ValueError("Nie znaleziono profilu.")
    brand = db.get(BrandKit, profile_id)
    policy = db.get(ProfilePolicy, profile_id)
    visual = {}
    if asset_id is not None:
        asset = db.get(Asset, asset_id)
        if not asset or asset.profile_id != profile_id or asset.media_type != "image":
            raise ValueError("Nie znaleziono zdjęcia w tym profilu.")
        try:
            stored = json.loads(asset.tags or "{}")
        except Exception:
            stored = {}
        vision = stored.get("vision") if isinstance(stored, dict) else None
        if not isinstance(vision, dict) or not str(vision.get("subject") or "").strip():
            try:
                assessed = ai_quality.assess(asset, profile.description, use_vision=True)
            except Exception as exc:
                raise RuntimeError(
                    "Nie udało się przeanalizować zdjęcia. Uruchom lokalny model vision i spróbuj ponownie."
                ) from exc
            asset.tags = ai_quality.merge_quality_tags(asset, assessed)
            asset.ai_score = assessed.get("overall_score")
            db.add(asset)
            db.commit()
            vision = assessed.get("vision") or {}
        visual = {
            "asset_id": asset.id,
            "filename": asset.filename,
            "subject": str(vision.get("subject") or ""),
            "tags": list(vision.get("tags") or [])[:12],
            "issues": list(vision.get("issues") or [])[:6],
        }
    clean_topic = str(topic or "").strip()
    if not clean_topic and not visual:
        raise ValueError("Podaj temat albo wybierz zdjęcie.")
    context = {
        "profile_name": profile.name,
        "profile_description": profile.description,
        "tone": profile.tone_prompt,
        "brand_voice": brand.brand_voice if brand else "",
        "brand_category": brand.category if brand else "",
        "brand_tagline": brand.tagline if brand else "",
        "language": policy.language if policy else "pl",
        "topic": clean_topic,
        "visual_context": visual,
        "existing_copy_to_refine": existing_copy,
    }
    # The model receives a new self-contained request, not conversation history.
    user_message = json.dumps(context, ensure_ascii=False)
    local_model = os.getenv("CONTENT_OS_PLANNER_MODEL", "").strip()
    if local_model:
        base = os.getenv("CONTENT_OS_PLANNER_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
        try:
            response = httpx.post(
                base + "/chat/completions",
                json={"model": local_model, "temperature": 0.55, "max_tokens": 1400,
                      "messages": [
                          {"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": user_message},
                      ]},
                timeout=90,
            )
            response.raise_for_status()
            raw = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise RuntimeError("Lokalny model AI Copy nie odpowiedział poprawnie.") from exc
        source = "local_planner"
    elif os.getenv("OPENAI_API_KEY", "").strip():
        raw, _ = openai_copy.generate_reply(
            instructions=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )
        source = "openai_copy"
    else:
        raise RuntimeError("Skonfiguruj CONTENT_OS_PLANNER_MODEL (lokalnie) albo OPENAI_API_KEY, aby generować copy.")
    try:
        options = _parse_reply(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError("Model nie zwrócił prawidłowych wariantów copy. Spróbuj ponownie.") from exc
    return {"profile_id": profile_id, "source": source, "visual_context": visual, "options": options}
