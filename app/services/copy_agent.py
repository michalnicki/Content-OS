from __future__ import annotations
import json
import os
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, BrandKit, EditorialSlot, Profile, ProfilePolicy, ResearchSignal, ReviewOption

def _cfg():
    return {
        "base_url":os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
    }

def _asset_context(db:Session,ids:list[int],profile_id:str)->list[dict]:
    out=[]
    for aid in ids:
        asset=db.get(Asset,aid)
        if not asset or asset.profile_id!=profile_id:
            continue
        try:
            data=json.loads(asset.tags or "{}")
        except Exception:
            data={}
        vision=data.get("vision") if isinstance(data,dict) and isinstance(data.get("vision"),dict) else {}
        out.append({
            "id":asset.id,
            "filename":asset.filename,
            "subject":vision.get("subject",""),
            "tags":vision.get("tags",[]),
            "quality":asset.ai_score,
        })
    return out

def _research_context(db:Session,slot:EditorialSlot)->list[dict]:
    try:
        ids=[int(x) for x in json.loads(slot.research_refs_json or "[]")]
    except Exception:
        ids=[]
    out=[]
    for rid in ids[:10]:
        row=db.get(ResearchSignal,rid)
        if not row or row.profile_id!=slot.profile_id:
            continue
        out.append({
            "id":row.id,
            "source":row.source,
            "type":row.signal_type,
            "topic":row.topic,
            "summary":row.summary,
            "source_url":row.source_url,
            "score":row.score,
            "confidence":row.confidence,
            "observed_at":row.observed_at.isoformat() if row.observed_at else None,
            "valid_from":row.valid_from.isoformat() if row.valid_from else None,
        })
    return out

def write_slot_copy(db:Session,slot:EditorialSlot)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model do planowania/copy")
    profile=db.get(Profile,slot.profile_id)
    policy=db.get(ProfilePolicy,slot.profile_id)
    brand=db.get(BrandKit,slot.profile_id)
    options=db.scalars(select(ReviewOption).where(
        ReviewOption.slot_id==slot.id,
        ReviewOption.status=="COPY_PENDING"
    ).order_by(ReviewOption.option_no)).all()
    if not options:
        return {"slot_id":slot.id,"updated":0}
    payload=[]
    for option in options:
        ids=json.loads(option.asset_ids_json or "[]")
        payload.append({
            "option_id":option.id,
            "option_no":option.option_no,
            "assets":_asset_context(db,ids,slot.profile_id),
        })
    system=(
        "You are Copy Agent in Content OS. Return ONLY JSON. Write natural social copy for the profile. "
        "Use the actual media descriptions, Creative Planner brief and supplied research evidence. Treat research evidence as context, not as a requirement to mention a trend explicitly. Never invent locations, clients, events, metrics or facts. "
        "Write in the profile language supplied in the payload and adapt the copy to the target platform. "
        "Brand voice is a strong instruction unless it conflicts with factual accuracy. Avoid generic influencer language, fake urgency and forced CTA. "
        "When multiple options are requested, make them meaningfully different in hook, rhythm and angle while keeping the same facts and brand voice."
    )
    user={
        "profile":{
            "id":profile.id if profile else slot.profile_id,
            "description":profile.description if profile else "",
            "tone_prompt":profile.tone_prompt if profile else "",
            "language":policy.language if policy else "pl",
            "region":policy.region if policy else "PL",
            "brand_voice":brand.brand_voice if brand else "",
            "brand_tagline":brand.tagline if brand else "",
            "brand_category":brand.category if brand else "",
        },
        "slot":{
            "theme":slot.theme,
            "objective":slot.objective,
            "platform":slot.platform,
            "format":slot.format,
            "content_tier":slot.content_tier,
            "scheduled_for":slot.scheduled_for.isoformat(),
            "rationale":slot.rationale,
            "creative_brief":json.loads(slot.creative_brief_json or "{}"),
        },
        "research_evidence":_research_context(db,slot),
        "options":payload,
        "schema":{
            "items":[
                {"option_id":"integer","title":"string","caption":"string","rationale":"short string"}
            ]
        },
    }
    from . import multi_profile
    user['target_brand']=multi_profile.brand_context(db,slot.profile_id)
    r=httpx.post(
        cfg["base_url"]+"/chat/completions",
        json={
            "model":cfg["model"],
            "temperature":0.55,
            "max_tokens":3500,
            "messages":[
                {"role":"system","content":system},
                {"role":"user","content":json.dumps(user,ensure_ascii=False)},
            ],
        },
        timeout=180,
    )
    r.raise_for_status()
    raw=r.json()["choices"][0]["message"]["content"]
    if isinstance(raw,list):
        raw="".join(x.get("text","") for x in raw if isinstance(x,dict))
    raw=str(raw).strip()
    fence=chr(96)*3
    if raw.startswith(fence):
        raw=raw.split("\n",1)[-1].rsplit(fence,1)[0].strip()
    data=json.loads(raw)
    items=data.get("items") if isinstance(data,dict) else None
    if not isinstance(items,list):
        raise ValueError("Copy Agent zwrócił niepoprawny JSON")
    by_id={}
    for x in items:
        if not isinstance(x,dict):
            continue
        try:
            oid=int(x.get("option_id"))
        except Exception:
            continue
        by_id[oid]=x
    updated=0
    for option in options:
        item=by_id.get(option.id)
        if not item:
            continue
        caption=str(item.get("caption") or "").strip()
        if not caption:
            continue
        option.caption=caption
        extra=str(item.get("rationale") or "").strip()
        if extra:
            option.rationale=(option.rationale+" | "+extra).strip(" |")
        option.status="READY"
        db.add(option)
        updated+=1
    if updated:
        slot.status="WAITING_FOR_HUMAN"
        db.add(slot)
    db.commit()
    return {
        "slot_id":slot.id,
        "updated":updated,
        "option_ids":[x.id for x in options if x.status=="READY"],
    }
