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


def build_generic_prompt_batch(slot: dict, profile: dict, candidates: int = 4) -> dict:
    """Create prompts for a normal brand/content profile without identity-workflow assumptions."""
    cfg = _cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model planujący")
    system = (
        "You are a visual prompt planner for Content OS. Return ONLY valid JSON. "
        "Create production-ready image prompts for a normal brand/content profile. "
        "Do not assume a fixed person identity. Do not design or modify ComfyUI graphs. "
        "Use the supplied editorial slot, objective and creative brief."
    )
    user = {
        "task": "Create visual generation variants for this social content slot",
        "profile": {
            "id": profile.get("id"),
            "name": profile.get("name"),
            "description": profile.get("description", ""),
            "tone_prompt": profile.get("tone_prompt", ""),
        },
        "slot": slot,
        "requirements": {
            "candidate_count": max(1, min(int(candidates), 8)),
            "output_schema": {
                "global_negative": "string",
                "items": [{
                    "key": "string",
                    "positive": "string",
                    "negative": "string",
                    "seed_hint": "integer|null",
                    "notes": "string"
                }]
            }
        }
    }
    response = httpx.post(
        cfg["base_url"] + "/chat/completions",
        json={
            "model": cfg["model"],
            "temperature": 0.5,
            "max_tokens": 4000,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)}
            ]
        },
        timeout=180,
    )
    response.raise_for_status()
    raw = response.json()["choices"][0]["message"]["content"]
    if isinstance(raw, list):
        raw = "".join(x.get("text", "") for x in raw if isinstance(x, dict))
    raw = str(raw).strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = raw.split("\n", 1)[-1].rsplit(fence, 1)[0].strip()
    data = json.loads(raw)
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("Prompt Agent zwrócił niepoprawny JSON")
    clean = []
    for i, item in enumerate(items[:max(1, min(int(candidates), 8))]):
        if not isinstance(item, dict) or not str(item.get("positive") or "").strip():
            continue
        clean.append({
            "key": str(item.get("key") or f"variant-{i+1:02d}"),
            "positive": str(item.get("positive") or "").strip(),
            "negative": str(item.get("negative") or "").strip(),
            "seed_hint": item.get("seed_hint") if isinstance(item.get("seed_hint"), int) else None,
            "notes": str(item.get("notes") or ""),
        })
    if not clean:
        raise ValueError("Prompt Agent nie zwrócił żadnego poprawnego promptu")
    return {
        "global_negative": str(data.get("global_negative") or "") if isinstance(data, dict) else "",
        "items": clean,
    }
