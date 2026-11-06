from __future__ import annotations
import json
import os
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Profile, ResearchSignal

SOURCES_FOR_SYNTHESIS={
    "calendar_pl","brave_web_trends","brave_news","brave_reddit","brave_tiktok",
    "serpapi_trends","serpapi_discovery","reddit","gdelt_news","tiktok_business_discovery"
}

def _cfg()->dict:
    return {
        "base_url":os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
    }

def synthesize(db:Session,profile_id:str,limit:int=12)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        return {"profile_id":profile_id,"created":0,"available":False}
    profile=db.get(Profile,profile_id)
    if not profile:
        raise RuntimeError("Profile not found")
    since=datetime.utcnow()-timedelta(days=14)
    rows=db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id==profile_id,
        ResearchSignal.observed_at>=since,
        ResearchSignal.source.in_(SOURCES_FOR_SYNTHESIS)
    ).order_by(ResearchSignal.score.desc().nullslast(),ResearchSignal.observed_at.desc()).limit(120)).all()
    if not rows:
        return {"profile_id":profile_id,"created":0,"available":True,"reason":"no evidence"}
    evidence=[]
    for row in rows:
        evidence.append({
            "id":row.id,"source":row.source,"type":row.signal_type,"topic":row.topic,
            "summary":row.summary,"score":row.score,"confidence":row.confidence,
            "valid_from":row.valid_from.isoformat() if row.valid_from else None,
            "valid_until":row.valid_until.isoformat() if row.valid_until else None,
            "source_url":row.source_url,
        })
    system=(
        "You are Research Synthesizer inside Content OS. Return ONLY valid JSON. "
        "Find concrete editorial opportunities supported by the supplied evidence. "
        "Never invent trends, events, metrics or facts. Every opportunity MUST cite at least one evidence_id from the input. "
        "Prefer specific useful topics over generic advice. Merge duplicate evidence. "
        "Do not propose an event post just because a holiday exists if it is clearly unrelated to the profile."
    )
    user={
        "profile":{"id":profile.id,"name":profile.name,"type":profile.profile_type,"description":profile.description},
        "evidence":evidence,
        "schema":{"items":[{
            "topic":"short reusable topic",
            "summary":"why this is timely/relevant",
            "evidence_ids":["integer"],
            "score":"0..100",
            "confidence":"0..1",
            "valid_from":"ISO datetime|null",
            "valid_until":"ISO datetime|null"
        }]},
        "max_items":limit,
    }
    response=httpx.post(cfg["base_url"]+"/chat/completions",json={
        "model":cfg["model"],"temperature":0.15,"max_tokens":3000,
        "messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(user,ensure_ascii=False)}]
    },timeout=180)
    response.raise_for_status()
    raw=response.json()["choices"][0]["message"]["content"]
    if isinstance(raw,list):
        raw="".join(x.get("text","") for x in raw if isinstance(x,dict))
    raw=str(raw).strip()
    fence=chr(96)*3
    if raw.startswith(fence):
        raw=raw.split("\n",1)[-1].rsplit(fence,1)[0].strip()
    data=json.loads(raw)
    items=data.get("items") if isinstance(data,dict) else None
    if not isinstance(items,list):
        raise ValueError("Research Synthesizer zwrócił niepoprawny JSON")
    evidence_by_id={x["id"]:x for x in evidence}
    created=[]
    for item in items[:limit]:
        if not isinstance(item,dict):
            continue
        topic=" ".join(str(item.get("topic") or "").split()).strip()[:500]
        if not topic:
            continue
        ids=[]
        for value in item.get("evidence_ids") or []:
            try:eid=int(value)
            except Exception:continue
            if eid in evidence_by_id and eid not in ids:
                ids.append(eid)
        if not ids:
            continue
        try:score=max(0.0,min(100.0,float(item.get("score") or 0)))
        except Exception:score=0.0
        try:confidence=max(0.0,min(1.0,float(item.get("confidence") or 0)))
        except Exception:confidence=0.0
        if confidence<0.35:
            continue
        def parse_dt(value):
            if not value:return None
            try:
                dt=datetime.fromisoformat(str(value).replace("Z","+00:00"))
                return dt.replace(tzinfo=None) if dt.tzinfo is None else dt.astimezone(timezone.utc).replace(tzinfo=None)
            except Exception:return None
        row=ResearchSignal(
            profile_id=profile_id,source="research_synthesizer",
            signal_type="synthesized_opportunity",topic=topic,
            summary=str(item.get("summary") or "").strip()[:4000],
            source_url=evidence_by_id[ids[0]].get("source_url") or "",
            region=rows[0].region if rows else "",
            score=score,confidence=confidence,observed_at=datetime.utcnow(),
            valid_from=parse_dt(item.get("valid_from")),
            valid_until=parse_dt(item.get("valid_until")),
            raw_json=json.dumps({
                "evidence_ids":ids,
                "evidence":[evidence_by_id[x] for x in ids],
            },ensure_ascii=False)
        )
        db.add(row);created.append(row)
    db.commit()
    return {"profile_id":profile_id,"created":len(created),"available":True,"signal_ids":[x.id for x in created]}
