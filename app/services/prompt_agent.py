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

def _headers() -> dict:
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}

def _prompt_batch_response_format(candidates: int) -> dict:
    minimum = 1 if candidates == 1 else max(3, min(candidates, 6))
    item_schema = {
        "type": "object",
        "properties": {
            "key": {"type": "string"},
            "positive": {"type": "string"},
            "negative": {"type": "string"},
            "seed_hint": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "notes": {"type": "string"},
        },
        "required": ["key", "positive", "negative", "seed_hint", "notes"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "content_os_prompt_batch",
            "schema": {
                "type": "object",
                "properties": {
                    "session_title": {"type": "string"},
                    "global_negative": {"type": "string"},
                    "items": {
                        "type": "array",
                        "items": item_schema,
                        "minItems": minimum,
                        "maxItems": candidates,
                    },
                },
                "required": ["session_title", "global_negative", "items"],
                "additionalProperties": False,
            },
        },
    }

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
        "profile": profile,
        "slot": slot,
        "requirements": {
            "candidate_count": candidates,
            "same_identity": profile.get("fixed_identity", False),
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
        headers=_headers(),
        json={
            "model": cfg["model"],
            "temperature": 0.35,
            "max_tokens": 2200 if candidates == 1 else 3500,
            "response_format": _prompt_batch_response_format(candidates),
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
    minimum = 1 if candidates == 1 else max(3, min(candidates, 6))
    if len(data["items"]) < minimum:
        raise ValueError("Prompt Agent zwrócił zbyt mało wariantów")
    data["items"] = data["items"][:candidates]
    for i, item in enumerate(data["items"]):
        if not isinstance(item, dict) or not isinstance(item.get("positive"), str) or not item["positive"].strip():
            raise ValueError(f"Niepoprawny prompt w pozycji {i}")
        item.setdefault("key", f"shot-{i+1:02d}")
        item.setdefault("negative", "")
        item.setdefault("seed_hint", None)
        item.setdefault("notes", "")
    return data


def build_session_prompt_batch(slots:list[dict],profile:dict)->dict:
    """One LLM call creates prompts for every AI-model editorial slot in a content session."""
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model planujący")
    normalized=[]
    for slot in slots:
        fmt=str(slot.get("format") or "photo")
        candidate_count=18 if fmt=="carousel" else 12
        normalized.append({
            "slot_id":int(slot["id"]),
            "theme":slot.get("theme",""),
            "format":fmt,
            "objective":slot.get("objective",""),
            "content_tier":slot.get("content_tier","STANDARD"),
            "scheduled_for":slot.get("scheduled_for"),
            "rationale":slot.get("rationale",""),
            "creative_brief":slot.get("creative_brief") or {},
            "candidate_count":candidate_count,
        })
    system=(
        "You are Session Prompt Agent for Content OS. Return ONLY valid JSON. "
        "Plan ALL supplied editorial slots in ONE response. "
        "One fixed ComfyUI workflow already exists: never design, select or modify workflows. "
        "For each slot create a coherent mini-session and only prompt text / allowed per-image values. "
        "The fictional adult model identity is fixed by the workflow; do not redefine identity. "
        "Keep each slot internally coherent but create visual variety across the whole content session."
    )
    user={
        "task":"Create prompt batches for the complete upcoming social content session",
        "profile":{"id":profile.get("id"),"description":profile.get("description","")},
        "slots":normalized,
        "requirements":{
            "same_fixed_identity":True,
            "sfw_feed":True,
            "current_generation_policy":"SFW only until a separately approved production line exists",
            "content_tiers":[x.get("content_tier") for x in normalized],
            "one_fixed_workflow":True,
            "schema":{
                "slots":[{
                    "slot_id":"integer",
                    "session_title":"string",
                    "global_negative":"string",
                    "items":[{
                        "key":"string","positive":"string","negative":"string",
                        "seed_hint":"integer|null","notes":"string"
                    }]
                }]
            }
        }
    }
    response=httpx.post(
        cfg["base_url"]+"/chat/completions",
        json={
            "model":cfg["model"],"temperature":0.45,"max_tokens":12000,
            "messages":[
                {"role":"system","content":system},
                {"role":"user","content":json.dumps(user,ensure_ascii=False)}
            ]
        },
        timeout=300,
    )
    response.raise_for_status()
    raw=response.json()["choices"][0]["message"]["content"]
    if isinstance(raw,list):
        raw="".join(x.get("text","") for x in raw if isinstance(x,dict))
    raw=str(raw).strip()
    fence=chr(96)*3
    if raw.startswith(fence):
        raw=raw.split("\n",1)[-1].rsplit(fence,1)[0].strip()
    data=json.loads(raw)
    rows=data.get("slots") if isinstance(data,dict) else None
    if not isinstance(rows,list):
        raise ValueError("Session Prompt Agent zwrócił niepoprawny JSON")
    requested={x["slot_id"]:x for x in normalized}
    returned={}
    for row in rows:
        if not isinstance(row,dict):
            continue
        try:slot_id=int(row.get("slot_id"))
        except Exception:continue
        if slot_id not in requested or slot_id in returned:
            continue
        items=row.get("items")
        if not isinstance(items,list):
            continue
        expected=requested[slot_id]["candidate_count"]
        clean=[]
        for i,item in enumerate(items[:expected]):
            if not isinstance(item,dict) or not str(item.get("positive") or "").strip():
                continue
            clean.append({
                "key":str(item.get("key") or f"shot-{i+1:02d}"),
                "positive":str(item.get("positive") or "").strip(),
                "negative":str(item.get("negative") or "").strip(),
                "seed_hint":item.get("seed_hint") if isinstance(item.get("seed_hint"),int) else None,
                "notes":str(item.get("notes") or ""),
            })
        if len(clean)<max(3,min(expected,6)):
            continue
        returned[slot_id]={
            "slot_id":slot_id,
            "session_title":str(row.get("session_title") or requested[slot_id]["theme"]),
            "global_negative":str(row.get("global_negative") or ""),
            "items":clean,
        }
    missing=[slot_id for slot_id in requested if slot_id not in returned]
    if missing:
        raise ValueError("Session Prompt Agent nie zwrócił poprawnych batchy dla slotów: "+", ".join(map(str,missing)))
    return {
        "session_title":str(data.get("session_title") or "Content OS AI model session"),
        "slots":[returned[x["slot_id"]] for x in normalized],
    }


PROMPT_AGENT_VERSION = "daily-brief-v1"
MANUAL_WORKFLOW = "generowanie grafiki (comfyUI)"
FORMATS = {"post": (1024, 1280), "square": (1024, 1024), "story": (768, 1344), "landscape": (1344, 768)}


def generate_manual(db, profile_id: str, brief: str, image_format: str, *, client_id: str):
    """Fresh context per call, one local LM call, no raw-text fallback."""
    from ..models import BrandKit, Profile, ProfilePolicy
    from . import brand_kit, comfy_engine, lmstudio_manager
    if len(brief.strip()) < 3:
        raise ValueError("Opisz pomysł na obraz.")
    profile = db.get(Profile, profile_id)
    if not profile:
        raise ValueError("Profile not found")
    policy = db.get(ProfilePolicy, profile_id)
    fixed = bool(policy and policy.generation_mode == "fixed_comfy_workflow")
    template_id = "modelka" if fixed else MANUAL_WORKFLOW
    context = {"id": profile.id, "description": profile.description, "tone": profile.tone_prompt,
               "brand_kit": brand_kit.serialize(db.get(BrandKit, profile.id), profile.id), "fixed_identity": fixed}
    try:
        lmstudio_manager.restore_for_ai_stage("plan")
        spec = build_prompt_batch({"user_brief": brief, "format": image_format}, context, candidates=1)
    except Exception as exc:
        detail = str(exc).strip() or exc.__class__.__name__
        if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
            try:
                body = str(exc.response.text or "").strip()[:700]
            except Exception:
                body = ""
            detail = f"HTTP {exc.response.status_code}" + (f": {body}" if body else "")
        raise RuntimeError(
            "Prompt Agent nie zakończył przygotowania promptu. "
            "Obraz nie został wysłany do ComfyUI. Szczegóły: " + detail
        ) from exc
    item = spec["items"][0]
    positive = item["positive"].strip()
    negative_parts = [spec.get("global_negative", ""), item.get("negative", "")]
    if not 1 <= len(positive) <= 20000 or any(not isinstance(x, str) or len(x) > 10000 for x in negative_parts):
        raise ValueError("Prompt Agent zwrócił niepoprawne prompty")
    negative = ", ".join(x.strip() for x in negative_parts if x.strip())
    width, height = FORMATS[image_format]
    defaults = comfy_engine._metadata(comfy_engine._template_path(template_id)).get("defaults") or {}
    # Only server-maintained presets supply technical parameters; model output
    # can never name nodes, models, samplers or arbitrary workflow inputs.
    inputs = {} if fixed else {k: v for k, v in defaults.items() if k in {
        "UNET_MODEL", "CLIP_MODEL", "VAE_MODEL", "STEPS", "CFG", "SAMPLER", "SCHEDULER"}}
    if not fixed:
        inputs["BATCH_SIZE"] = 1
    lmstudio_manager.unload_managed()
    result = comfy_engine.submit(template_id, positive_prompt=positive, negative_prompt=negative,
        seed=None, filename_prefix="content_os/" + profile_id,
        width=None if fixed else width, height=None if fixed else height,
        inputs=inputs, client_id=client_id, manual_limits=True)
    result["generation_debug"].update({
        "user_brief": brief, "prompt_agent_model": _cfg()["model"],
        "prompt_agent_version": PROMPT_AGENT_VERSION, "context_sources": ["user_brief", "profile", "brand_kit"],
        "context": context, "format": image_format,
    })
    return result
