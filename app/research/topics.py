from __future__ import annotations
import json
import os
from collections import Counter
from datetime import datetime, timedelta
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PerformanceSnapshot, Profile, ProfilePolicy

def _historical_themes(db:Session,profile_id:str,limit:int=8)->list[str]:
    since=datetime.utcnow()-timedelta(days=180)
    rows=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        PerformanceSnapshot.captured_at>=since
    ).order_by(PerformanceSnapshot.captured_at.desc()).limit(500)).all()
    latest={}
    for row in rows:
        key=(row.platform,row.external_content_id)
        if key not in latest:
            latest[key]=row
    counts=Counter(
        str(x.theme).strip().lower()
        for x in latest.values()
        if str(x.theme or "").strip() and len(str(x.theme).strip())<=120
    )
    return [theme for theme,_ in counts.most_common(limit)]

def _fallback_topics(profile:Profile,historical:list[str],limit:int)->list[str]:
    candidates=[]
    desc=(profile.description or "").replace("; ",",")
    candidates += [x.strip(" .") for x in desc.split(",") if x.strip(" .")]
    candidates += historical
    # Human-readable profile name can be useful for a brand, but internal type names are not research topics.
    if profile.name and profile.name.casefold() not in {"michał","michal","modelka ai"}:
        candidates.append(profile.name)
    out=[];seen=set()
    for value in candidates:
        clean=" ".join(str(value or "").split()).strip()
        key=clean.casefold()
        if len(clean)<3 or key in seen:
            continue
        seen.add(key);out.append(clean)
        if len(out)>=limit:
            break
    return out

def _llm_topics(db:Session,profile:Profile,historical:list[str],limit:int)->list[str]:
    model=os.getenv("CONTENT_OS_PLANNER_MODEL","").strip()
    if not model:
        return []
    base=os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/")
    policy=db.get(ProfilePolicy,profile.id)
    region=policy.region if policy else "PL"
    language=policy.language if policy else "pl"
    system=(
        "You are Research Query Planner in Content OS. Return ONLY JSON. "
        "Create concise search topics that external trend/news/community providers can actually query. "
        "Infer the account niche from profile description and historical themes. "
        "Do not use internal labels such as personal_brand, media_brand or ai_creator as query topics. "
        "Do not invent a business niche unsupported by profile context. "
        "Mix stable niche topics with specific adjacent concepts worth testing. "
        "Queries should be short noun phrases, not questions and not hashtags."
    )
    user={
        "profile":{
            "name":profile.name,
            "type":profile.profile_type,
            "description":profile.description,
            "region":region,
            "language":language,
        },
        "historical_themes":historical,
        "requested_count":limit,
        "schema":{"topics":["short query phrase"]},
    }
    response=httpx.post(
        base+"/chat/completions",
        json={
            "model":model,"temperature":0.25,"max_tokens":1000,
            "messages":[
                {"role":"system","content":system},
                {"role":"user","content":json.dumps(user,ensure_ascii=False)}
            ]
        },
        timeout=120,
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
    rows=data.get("topics") if isinstance(data,dict) else None
    if not isinstance(rows,list):
        raise ValueError("Research Query Planner zwrócił niepoprawny JSON")
    out=[];seen=set()
    for value in rows:
        clean=" ".join(str(value or "").split()).strip()[:120]
        key=clean.casefold()
        if len(clean)<3 or key in seen:
            continue
        seen.add(key);out.append(clean)
        if len(out)>=limit:
            break
    return out

def build_topics(db:Session,profile:Profile,limit:int=12)->list[str]:
    historical=_historical_themes(db,profile.id,8)
    fallback=_fallback_topics(profile,historical,limit)
    try:
        planned=_llm_topics(db,profile,historical,limit)
    except Exception:
        planned=[]
    # Prefer research-planned topics but preserve proven historical themes/fallback coverage.
    merged=[];seen=set()
    for value in planned+historical+fallback:
        clean=" ".join(str(value or "").split()).strip()
        key=clean.casefold()
        if not clean or key in seen:
            continue
        seen.add(key);merged.append(clean)
        if len(merged)>=limit:
            break
    return merged
