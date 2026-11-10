from __future__ import annotations
import base64
import io
import json
import math
import os
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageOps

from . import ai_quality

def _cfg()->dict:
    return {
        "base_url":os.getenv("CONTENT_OS_VISION_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_GENERATIVE_QA_MODEL",os.getenv("CONTENT_OS_VISION_MODEL","")).strip(),
        "identity_reference":os.getenv("CONTENT_OS_IDENTITY_REFERENCE_IMAGE","").strip(),
    }

def available()->bool:
    return bool(_cfg()["model"])

def _data_url(path:Path)->str:
    with Image.open(path) as original:
        im=ImageOps.exif_transpose(original).convert("RGB")
        im.thumbnail((1024,1024))
        buf=io.BytesIO()
        im.save(buf,"JPEG",quality=84)
    return "data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode("ascii")

def assess_generated(asset,profile_description:str="")->dict[str,Any]:
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Brak CONTENT_OS_GENERATIVE_QA_MODEL / CONTENT_OS_VISION_MODEL")
    candidate=ai_quality.resolve_image(asset)
    content=[
        {
            "type":"text",
            "text":(
                "You are a strict QA reviewer for a photorealistic AI-generated social image. "
                "Do not redesign the image. Inspect only visible quality. "
                "Check anatomy (especially hands/fingers/limbs/teeth/eyes), impossible geometry, "
                "clothing/background artifacts, duplicated objects, warped text/logos, skin/face artifacts, "
                "lighting consistency and photographic realism. "
                "If a second image is provided it is the identity reference: judge whether the generated person "
                "looks like the same fictional adult model while allowing pose, makeup, hairstyle, lighting and expression changes. "
                "Do not estimate age or infer sensitive traits. "
                f"Profile context: {profile_description[:500]}. "
                "Return ONLY JSON with: anatomy_score 0-100, artifact_cleanliness_score 0-100, "
                "realism_score 0-100, identity_score 0-100 or null when there is no reference, "
                "reject_reasons (array of concrete visible problems), notes (short string)."
            )
        },
        {"type":"image_url","image_url":{"url":_data_url(candidate)}},
    ]
    try:tags=json.loads(asset.tags or '{}')
    except (ValueError,TypeError):tags={}
    canonical=tags.get('generation',{}).get('identity') if isinstance(tags,dict) and isinstance(tags.get('generation',{}),dict) else None
    reference_path=None
    if canonical:
        content[0]['text']+=' This Asset has canonical identity provenance, not verified similarity. Set identity_score to null; this call verifies visual quality only.'
    if cfg["identity_reference"] and not canonical:
        ref=Path(cfg["identity_reference"])
        if ref.is_file():
            reference_path=ref
            content.append({"type":"image_url","image_url":{"url":_data_url(ref)}})
    response=httpx.post(
        cfg["base_url"]+"/chat/completions",
        json={
            "model":cfg["model"],
            "temperature":0.05,
            "max_tokens":700,
            "messages":[{"role":"user","content":content}],
        },
        timeout=150,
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
    if not isinstance(data,dict):
        raise ValueError("Generative QA zwrócił niepoprawny JSON")
    for key in ("anatomy_score","artifact_cleanliness_score","realism_score"):
        value=data.get(key)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=100:
            raise ValueError(f"Niepoprawny {key}")
    identity=data.get("identity_score")
    if identity is not None:
        if isinstance(identity,bool) or not isinstance(identity,(int,float)) or not math.isfinite(identity) or not 0<=identity<=100:
            raise ValueError("Niepoprawny identity_score")
    reasons=data.get("reject_reasons")
    if not isinstance(reasons,list):
        raise ValueError("reject_reasons musi być listą")
    anatomy=float(data["anatomy_score"])
    clean=float(data["artifact_cleanliness_score"])
    realism=float(data["realism_score"])
    identity_value=float(identity) if identity is not None and not canonical else None
    weights=[(anatomy,0.32),(clean,0.28),(realism,0.24)]
    if identity_value is not None:
        weights.append((identity_value,0.16))
    else:
        total=sum(w for _,w in weights)
        weights=[(v,w/total) for v,w in weights]
    score=round(sum(v*w for v,w in weights),1)
    hard_reject=(
        anatomy<58
        or clean<58
        or realism<52
        or (identity_value is not None and identity_value<60)
        or len(reasons)>=4
    )
    return {
        "score":score,
        "hard_reject":hard_reject,
        "anatomy_score":round(anatomy,1),
        "artifact_cleanliness_score":round(clean,1),
        "realism_score":round(realism,1),
        "identity_score":round(identity_value,1) if identity_value is not None else None,
        "identity_reference_used":bool(reference_path),
        "identity_validation":"NOT_VALIDATED" if canonical else "LEGACY_VISUAL_EVIDENCE_ONLY",
        "reject_reasons":[str(x)[:300] for x in reasons[:12]],
        "notes":str(data.get("notes") or "")[:1200],
    }
