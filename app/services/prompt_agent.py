from __future__ import annotations
import json
import os
import httpx

from . import lmstudio_chat

def _cfg() -> dict:
    compat_base = os.getenv("CONTENT_OS_PLANNER_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
    native_base = os.getenv("LM_STUDIO_NATIVE_BASE_URL", "").strip().rstrip("/")
    if not native_base:
        native_base = compat_base[:-3].rstrip("/") if compat_base.endswith("/v1") else compat_base
    return {
        "base_url": compat_base,
        "native_base": native_base,
        "model": os.getenv("CONTENT_OS_PLANNER_MODEL", "").strip(),
    }

def available() -> bool:
    return bool(_cfg()["model"])

def _headers() -> dict:
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}

def _native_chat(cfg: dict, system: str, user: dict, *, max_output_tokens: int) -> str:
    response = lmstudio_chat.post_native_chat(
        cfg["native_base"] + "/api/v1/chat",
        headers=_headers(),
        payload={
            "model": cfg["model"],
            "system_prompt": system,
            "input": json.dumps(user, ensure_ascii=False),
            "reasoning": "off",
            "temperature": 0.25,
            "max_output_tokens": max_output_tokens,
            "context_length": 8192,
            "store": False,
        },
        timeout=90,
    )
    response.raise_for_status()
    data = response.json()
    output = data.get("output") if isinstance(data, dict) else None
    if not isinstance(output, list):
        raise ValueError("Prompt Agent: LM Studio zwróciło niepoprawny format odpowiedzi")
    raw = "".join(
        str(item.get("content") or "")
        for item in output
        if isinstance(item, dict) and item.get("type") == "message"
    ).strip()
    if not raw:
        raise ValueError("Prompt Agent: LM Studio nie zwróciło treści")
    return raw


def build_prompt_batch(slot: dict, profile: dict, candidates: int = 12) -> dict:
    cfg = _cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model planujący")
    manual_mode = bool(profile.get("manual_mode") and slot.get("user_brief"))
    system = (
        "You are Prompt Agent for Content OS. Return ONLY valid JSON. "
        "Do not design or modify ComfyUI workflows. One fixed workflow already exists. "
        + (
            "This is MANUAL image generation. The user's user_brief is the absolute source of truth for subject, scene, objects, "
            "setting and intent. Never replace, reinterpret or steer it toward the active profile's category. "
            "If profile context conflicts with the brief, ignore the profile context completely. "
            "Do not introduce food, products, people, locations or themes that the user did not request. "
            if manual_mode else
            "Create prompt variations and only allowed per-image parameters."
        )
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
    raw = _native_chat(
        cfg,
        system + " Do not use Markdown fences. Output the JSON object immediately.",
        user,
        max_output_tokens=900 if candidates == 1 else 2800,
    )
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
    raw=_native_chat(
        cfg,
        system + " Do not use Markdown fences. Output the JSON object immediately.",
        user,
        max_output_tokens=8000,
    )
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
    from ..models import Profile, ProfilePolicy
    from . import comfy_engine, lmstudio_manager
    if len(brief.strip()) < 3:
        raise ValueError("Opisz pomysł na obraz.")
    profile = db.get(Profile, profile_id)
    if not profile:
        raise ValueError("Profile not found")
    policy = db.get(ProfilePolicy, profile_id)
    fixed = bool(policy and policy.generation_mode == "fixed_comfy_workflow")
    template_id = "modelka" if fixed else MANUAL_WORKFLOW
    # Manual generation is brief-first. Do not feed profile description/category/brand
    # semantics into the prompt agent: a restaurant profile must not turn "snow"
    # into soup. Fixed identity remains a workflow-level concern.
    context = {
        "id": profile.id,
        "fixed_identity": fixed,
        "manual_mode": True,
    }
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
        "prompt_agent_version": PROMPT_AGENT_VERSION, "context_sources": ["user_brief"],
        "context": context, "format": image_format,
    })
    return result
