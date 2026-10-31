from __future__ import annotations
import json
import os
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PerformanceSnapshot, Profile

def _cfg():
    return {
        "base_url":os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
    }

def classify_recent(db:Session,profile_id:str,limit:int=60)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        return {"profile_id":profile_id,"updated":0,"available":False}
    profile=db.get(Profile,profile_id)
    rows=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id
    ).order_by(PerformanceSnapshot.captured_at.desc()).limit(limit*3)).all()
    latest={}
    for row in rows:
        key=(row.platform,row.external_content_id)
        if key not in latest:
            latest[key]=row
    pending=[]
    for row in list(latest.values())[:limit]:
        try:raw=json.loads(row.raw_json or "{}")
        except Exception:raw={}
        if raw.get("theme_classified"):
            continue
        media=raw.get("media") if isinstance(raw.get("media"),dict) else {}
        caption=str(media.get("caption") or raw.get("caption") or "")
        pending.append({
            "snapshot_id":row.id,
            "caption":caption[:1200],
            "format":row.format,
            "current_theme":row.theme,
        })
    if not pending:
        return {"profile_id":profile_id,"updated":0,"available":True}
    system=(
        "You classify social posts into stable editorial themes for analytics. Return ONLY JSON. "
        "Use short reusable labels (1-3 words), not unique captions. Merge semantically equivalent posts. "
        "Examples of label granularity: wedding, automotive, landscape, portrait, BTS, food, travel, lifestyle. "
        "Do not infer facts that are absent from the supplied text."
    )
    user={
        "profile":{"name":profile.name if profile else profile_id,"description":profile.description if profile else ""},
        "items":pending,
        "schema":{"items":[{"snapshot_id":"integer","theme":"short reusable label","confidence":"0..1"}]},
    }
    r=httpx.post(cfg["base_url"]+"/chat/completions",json={
        "model":cfg["model"],"temperature":0.1,"max_tokens":2200,
        "messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(user,ensure_ascii=False)}]
    },timeout=180)
    r.raise_for_status()
    raw_text=r.json()["choices"][0]["message"]["content"]
    if isinstance(raw_text,list):
        raw_text="".join(x.get("text","") for x in raw_text if isinstance(x,dict))
    raw_text=str(raw_text).strip()
    fence=chr(96)*3
    if raw_text.startswith(fence):
        raw_text=raw_text.split("\n",1)[-1].rsplit(fence,1)[0].strip()
    data=json.loads(raw_text)
    items=data.get("items") if isinstance(data,dict) else []
    mapped={}
    for item in items:
        if not isinstance(item,dict):continue
        try:sid=int(item.get("snapshot_id"))
        except Exception:continue
        theme=" ".join(str(item.get("theme") or "").strip().lower().split())[:120]
        if theme:mapped[sid]=(theme,float(item.get("confidence") or 0))
    updated=0
    for src in pending:
        sid=src["snapshot_id"]
        if sid not in mapped:continue
        row=db.get(PerformanceSnapshot,sid)
        if not row:continue
        theme,confidence=mapped[sid]
        row.theme=theme
        try:raw=json.loads(row.raw_json or "{}")
        except Exception:raw={}
        if not isinstance(raw,dict):raw={}
        raw["theme_classified"]=True
        raw["theme_confidence"]=confidence
        row.raw_json=json.dumps(raw,ensure_ascii=False)
        db.add(row);updated+=1
    db.commit()
    return {"profile_id":profile_id,"updated":updated,"available":True}
