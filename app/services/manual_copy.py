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
from . import ai_quality, lmstudio_chat, openai_copy


SYSTEM_PROMPT = (
    "Write exactly 3 distinct, short, natural Facebook post captions for the "
    "specified brand. Respond ONLY with a JSON object with key 'options', an array "
    "of 3 objects containing 'caption' and 'angle'. "
    "Treat user-supplied topic text AND existing_copy_to_refine as the approved source of commercial/factual claims "
    "such as price, promotion duration, availability, ingredients, recipe, nutrition, "
    "location, dates or offer conditions. When refining copy, preserve confirmed facts from existing_copy_to_refine "
    "unless the user explicitly asks to remove or change them. "
    "For refinement instructions, follow a minimal-diff rule: if the user says add/dopisz/dodaj/keep/zostaw/change only X, "
    "modify only the requested element and preserve the existing hook, structure, factual claims and tone unless the user "
    "explicitly asks to rewrite them. Do not replace an existing hook with newly supplied factual information unless the user "
    "specifically asks to change the hook. "
    "The visual_context is descriptive evidence about what appears in the image only. "
    "You may use it for visual wording (e.g. hot dog, mustard, close-up, warm light), "
    "but NEVER promote visual tags into factual product attributes such as an ingredient list, "
    "recipe composition, health claim or exact product description unless the user explicitly supplied that fact. "
    "If a visual tag is uncertain or merely inferred, omit it from factual copy. "
    "Do not invent facts, discounts, ingredients, people, dates or locations not supplied. "
    "Keep the requested language and brand voice. No explanation, no Markdown."
)


def _native_base() -> str:
    configured = os.getenv("LM_STUDIO_NATIVE_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    compat = os.getenv("CONTENT_OS_PLANNER_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
    return compat[:-3].rstrip("/") if compat.endswith("/v1") else compat


def _headers() -> dict:
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


def _local_reply(model: str, user_message: str) -> str:
    response = lmstudio_chat.post_native_chat(
        _native_base() + "/api/v1/chat",
        headers=_headers(),
        payload={
            "model": model,
            "system_prompt": SYSTEM_PROMPT + " Output the JSON object immediately. No Markdown fences.",
            "input": user_message,
            "reasoning": "off",
            "temperature": 0.35,
            "max_output_tokens": 1200,
            "context_length": 8192,
            "store": False,
        },
        timeout=90,
    )
    response.raise_for_status()
    data = response.json()
    output = data.get("output") if isinstance(data, dict) else None
    if not isinstance(output, list):
        raise ValueError("AI Copy: LM Studio zwróciło niepoprawny format odpowiedzi")
    raw = "".join(
        str(item.get("content") or "")
        for item in output
        if isinstance(item, dict) and item.get("type") == "message"
    ).strip()
    if not raw:
        raise ValueError("AI Copy: LM Studio nie zwróciło treści")
    return raw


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
            "evidence_scope": "visual_only_not_product_facts",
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
        try:
            raw = _local_reply(local_model, user_message)
        except Exception as exc:
            detail = str(exc).strip() or exc.__class__.__name__
            if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
                try:
                    body = str(exc.response.text or "").strip()[:700]
                except Exception:
                    body = ""
                detail = f"HTTP {exc.response.status_code}" + (f": {body}" if body else "")
            raise RuntimeError("Lokalny model AI Copy nie odpowiedział poprawnie. Szczegóły: " + detail) from exc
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
        preview = str(raw or "").strip().replace("\n", " ")[:500]
        raise RuntimeError(
            "Model nie zwrócił prawidłowych wariantów copy. "
            + (f"Fragment odpowiedzi: {preview}" if preview else "Odpowiedź była pusta.")
        ) from exc
    return {"profile_id": profile_id, "source": source, "visual_context": visual, "options": options}
