from __future__ import annotations
import json
import os
import httpx

def _cfg() -> dict:
    return {
        "base_url": os.getenv("CONTENT_OS_PLANNER_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/"),
        "model": os.getenv("CONTENT_OS_PLANNER_MODEL", "").strip(),
    }

def available() -> bool:
    return bool(_cfg()["model"])

def build_prompt_batch(slot: dict, profile: dict, candidates: int = 12) -> dict:
    cfg = _cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model planujący")
    system = (
        "You are Session Prompt Agent for Content OS. Return ONLY valid JSON. "
        "Do not design or modify ComfyUI workflows. One fixed workflow already exists. "
        "Create prompt variations and only allowed per-image parameters."
    )
    user = {
        "task": "Create one coherent social media photo session batch",
        "profile": {"id": profile.get("id"), "description": profile.get("description", "")},
        "slot": slot,
        "requirements": {
            "candidate_count": candidates,
            "same_identity": True,
            "coherent_session": True,
            "sfw_feed": True,
            "output_schema": {
                "session_title": "string",
                "global_negative": "string",
                "items": [
                    {
                        "key": "string",
                        "positive": "string",
                        "negative": "string",
                        "seed_hint": "integer|null",
                        "notes": "string",
                    }
                ],
            },
        },
    }
    response = httpx.post(
        cfg["base_url"] + "/chat/completions",
        json={
            "model": cfg["model"],
            "temperature": 0.45,
            "max_tokens": 3500,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
            ],
        },
        timeout=180,
    )
    response.raise_for_status()
    raw = response.json()["choices"][0]["message"]["content"]
    if isinstance(raw, list):
        raw = "".join(x.get("text", "") for x in raw if isinstance(x, dict))
    raw = str(raw).strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("Prompt Agent zwrócił niepoprawny JSON")
    minimum = max(3, min(candidates, 6))
    if len(data["items"]) < minimum:
        raise ValueError("Prompt Agent zwrócił zbyt mało wariantów")
    data["items"] = data["items"][:candidates]
    for i, item in enumerate(data["items"]):
        if not isinstance(item, dict) or not str(item.get("positive", "")).strip():
            raise ValueError(f"Niepoprawny prompt w pozycji {i}")
        item.setdefault("key", f"shot-{i+1:02d}")
        item.setdefault("negative", "")
        item.setdefault("seed_hint", None)
        item.setdefault("notes", "")
    return data
