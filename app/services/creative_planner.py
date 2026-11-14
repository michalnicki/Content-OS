from __future__ import annotations
import json
import os
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EditorialSlot, Profile, ResearchSignal
from . import reference_library

def _cfg()->dict:
    return {
        "base_url":os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").rstrip("/"),
        "model":os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
    }

def enrich_session(db:Session,session_id:int,profile_id:str)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_PLANNER_MODEL")
    profile=db.get(Profile,profile_id)
    if not profile:
        raise RuntimeError("Profile not found")
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.session_id==session_id,
        EditorialSlot.status=="PLANNED"
    ).order_by(EditorialSlot.scheduled_for)).all()
    if not slots:
        return {"session_id":session_id,"updated":0}

    payload=[]
    for slot in slots:
        refs=[]
        try:ids=[int(x) for x in json.loads(slot.research_refs_json or "[]")]
        except Exception:ids=[]
        for rid in ids[:5]:
            signal=db.get(ResearchSignal,rid)
            if signal:
                refs.append({
                    "source":signal.source,"type":signal.signal_type,"topic":signal.topic,
                    "summary":signal.summary,"valid_from":signal.valid_from.isoformat() if signal.valid_from else None
                })
        references=reference_library.search(db,profile_id,slot.theme+" "+slot.media_query,6)
        payload.append({
            "slot_id":slot.id,
            "date":slot.scheduled_for.isoformat(),
            "theme":slot.theme,
            "lane":slot.lane,
            "format":slot.format,
            "objective":slot.objective,
            "rationale":slot.rationale,
            "research":refs,
            "visual_references":references,
        })

    system=(
        "You are Creative Planner in Content OS. Return ONLY valid JSON. "
        "For every editorial slot translate strategy/theme into a concrete VISUAL concept. "
        "The media_query must describe things that can actually be seen and therefore searched in a visual archive. "
        "Do not merely repeat an abstract event/topic name. Example: for Polish Independence Day, a useful visual query "
        "could include Polish flag, red-white colors, patriotic city decoration or another authentic visual symbol, "
        "but only when appropriate for the profile. "
        "For an existing-media profile never claim that the archive contains the requested image; Media Intelligence will verify it. "
        "For a generative profile create a concrete visual direction but do not write final ComfyUI prompts and do not modify workflow logic. "
        "Do not invent client names, locations, shoots, products or factual claims. Keep concepts varied across the calendar."
    )
    from ..models import ContentSession
    session=db.get(ContentSession,session_id)
    user={
        "operator_brief":session.goal if session else "",
        "profile":{
            "id":profile.id,"name":profile.name,"type":profile.profile_type,
            "description":profile.description,"tone":profile.tone_prompt
        },
        "slots":payload,
        "schema":{
            "slots":[{
                "slot_id":"integer",
                "media_query":"short concrete visual search phrase",
                "visual_concept":"1-2 sentence concrete visual direction",
                "content_angle":"short editorial angle",
                "visual_keywords":["3-10 concrete visible concepts"],
                "must_have":["optional visible constraints"],
                "avoid":["visual/repetition constraints"],
                "reference_ids":["optional supplied visual reference ids actually used"],
            }]
        }
    }
    from . import multi_profile
    if session:
        _,entry,_=multi_profile.evidence(db,session)
        if entry:
            user['target_brand']=multi_profile.brand_context(db,profile_id)
            user['coordination']={'calendar_considered':[(s.get('creative_brief') or {}).get('coordination',{}) for s in json.loads(session.plan_json or '{}').get('slots',[])],
                'reuse_execution':'PLANNING_ONLY; do not copy sibling assets or messages'}
    r=httpx.post(
        cfg["base_url"]+"/chat/completions",
        json={
            "model":cfg["model"],"temperature":0.35,"max_tokens":6000,
            "messages":[
                {"role":"system","content":system},
                {"role":"user","content":json.dumps(user,ensure_ascii=False)}
            ]
        },
        timeout=240,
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
    rows=data.get("slots") if isinstance(data,dict) else None
    if not isinstance(rows,list):
        raise ValueError("Creative Planner zwrócił niepoprawny JSON")
    by_id={}
    for row in rows:
        if not isinstance(row,dict):continue
        try:sid=int(row.get("slot_id"))
        except Exception:continue
        by_id[sid]=row

    updated=0;missing=[]
    for slot in slots:
        row=by_id.get(slot.id)
        if not row:
            missing.append(slot.id);continue
        media_query=str(row.get("media_query") or "").strip()
        if not media_query:
            missing.append(slot.id);continue
        try:brief=json.loads(slot.creative_brief_json or "{}")
        except Exception:brief={}
        if not isinstance(brief,dict):brief={}
        supplied_rows=payload[[x["slot_id"] for x in payload].index(slot.id)].get("visual_references",[])
        supplied_map={int(x["id"]):x for x in supplied_rows if x.get("id") is not None}
        selected_refs=[]
        selected_reference_context=[]
        for value in (row.get("reference_ids") or []):
            try: rid=int(value)
            except Exception: continue
            if rid in supplied_map:
                selected_refs.append(rid)
                ref=supplied_map[rid]
                selected_reference_context.append({
                    "id":rid,
                    "type":ref.get("reference_type","general"),
                    "description":ref.get("description",""),
                    "tags":ref.get("tags",[])[:12],
                    "source_url":ref.get("source_url",""),
                })
        brief.update({
            "visual_concept":str(row.get("visual_concept") or "").strip(),
            "content_angle":str(row.get("content_angle") or "").strip(),
            "visual_keywords":[str(x) for x in (row.get("visual_keywords") or [])][:12],
            "must_have":[str(x) for x in (row.get("must_have") or [])][:10],
            "avoid":[str(x) for x in (row.get("avoid") or [])][:10],
            "visual_reference_ids":selected_refs[:8],
            "visual_references":selected_reference_context[:8],
            "creative_planner_version":2,
        })
        slot.media_query=media_query[:1500]
        slot.creative_brief_json=json.dumps(brief,ensure_ascii=False)
        db.add(slot);updated+=1
    db.commit()
    return {"session_id":session_id,"updated":updated,"missing_slot_ids":missing}
