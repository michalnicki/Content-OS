from __future__ import annotations
import json
import os
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, EditorialSlot, Profile, ReviewOption

def _cfg():
    return {
        "base_url":os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
    }

def _asset_context(db:Session,ids:list[int])->list[dict]:
    out=[]
    for aid in ids:
        asset=db.get(Asset,aid)
        if not asset:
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

def write_slot_copy(db:Session,slot:EditorialSlot)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL na lokalny model do planowania/copy")
    profile=db.get(Profile,slot.profile_id)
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
            "assets":_asset_context(db,ids),
        })
    system=(
        "You are Copy Agent in Content OS. Return ONLY JSON. Write natural social copy for the profile. "
        "Use the actual media descriptions and editorial context. Never invent locations, clients, events or facts. "
        "Avoid generic influencer language and forced CTA. Each option may receive slightly different copy if its media differs."
    )
    user={
        "profile":{
            "id":profile.id if profile else slot.profile_id,
            "description":profile.description if profile else "",
            "tone_prompt":profile.tone_prompt if profile else "",
        },
        "slot":{
            "theme":slot.theme,
            "objective":slot.objective,
            "format":slot.format,
            "scheduled_for":slot.scheduled_for.isoformat(),
            "rationale":slot.rationale,
        },
        "options":payload,
        "schema":{
            "items":[
                {"option_id":"integer","title":"string","caption":"string","rationale":"short string"}
            ]
        },
    }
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
