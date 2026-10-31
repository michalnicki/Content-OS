from __future__ import annotations
import json
from datetime import datetime, timedelta, time
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ContentSession, EditorialSlot, ResearchSignal
from .strategy_engine import build_strategy

DEFAULT_HOURS=[18,19,17,20,18,19,16]

def _event_map(db:Session, profile_id:str, start:datetime, end:datetime):
    rows=db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id==profile_id,
        ResearchSignal.valid_from.is_not(None),
        ResearchSignal.valid_from>=start,
        ResearchSignal.valid_from<=end
    ).order_by(ResearchSignal.valid_from)).all()
    out={}
    for r in rows:
        out.setdefault(r.valid_from.date(),[]).append(r)
    return out

def _lane_sequence(allocation:dict,total:int)->list[str]:
    seq=[]
    seq += ["proven"]*int(allocation.get("proven",0))
    seq += ["adjacent"]*int(allocation.get("adjacent",0))
    seq += ["experiment"]*int(allocation.get("experiments",0))
    if not seq: seq=["experiment"]*total
    if len(seq)<total: seq += ["experiment"]*(total-len(seq))
    return seq[:total]

def _pick_theme(themes:list[dict], lane:str, index:int)->dict:
    if not themes:
        return {"theme":"general","priority_score":0.0,"events":[],"sources":[]}
    if lane=="proven":
        pool=[x for x in themes if x.get("performance_confidence",0)>=0.5] or themes
    elif lane=="adjacent":
        pool=[x for x in themes if x.get("market_score",0)>0 or 0<x.get("performance_confidence",0)<0.5] or themes
    else:
        pool=[x for x in themes if x.get("performance_confidence",0)<0.34] or themes
    return pool[index%len(pool)]

def build_session_plan(db:Session, session:ContentSession, horizon_days:int=30)->dict:
    strategy=build_strategy(db,session.profile_id,horizon_days)
    start=(datetime.utcnow()+timedelta(days=1)).replace(minute=0,second=0,microsecond=0)
    existing=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==session.profile_id,
        EditorialSlot.session_id!=session.id,
        EditorialSlot.scheduled_for>=start,
        EditorialSlot.status.notin_(["REVIEW_REJECTED","ERROR","CANCELLED"])
    ).order_by(EditorialSlot.scheduled_for.desc()).limit(1)).first()
    if existing and existing.scheduled_for>=start:
        start=(existing.scheduled_for+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+timedelta(days=horizon_days)
    events=_event_map(db,session.profile_id,start,end)
    target=int(strategy["frequency"]["target_posts"])
    interval=max(1.0,horizon_days/max(1,target))
    lanes=_lane_sequence(strategy["allocation"],target)
    themes=strategy.get("themes",[])
    slots=[]
    used_dates=set()
    theme_counts={}
    for i in range(target):
        raw_day=min(horizon_days-1,round(i*interval))
        day=(start+timedelta(days=raw_day)).date()
        # spread collisions forward within the horizon
        while day in used_dates and day < end.date():
            day += timedelta(days=1)
        if day>=end.date():
            day=(start+timedelta(days=min(horizon_days-1,raw_day))).date()
        used_dates.add(day)
        lane=lanes[i]
        theme=_pick_theme(themes,lane,i)
        day_events=events.get(day,[])
        event=day_events[0] if day_events else None
        if event:
            theme_name=event.topic
            rationale=f"Zweryfikowane wydarzenie kalendarzowe: {event.topic}. Wykorzystać tylko, jeśli media i ton profilu są autentycznie dopasowane."
            refs=[event.id]
        else:
            theme_name=theme.get("theme","general")
            rationale=f"{lane}: priorytet strategii {theme.get('priority_score',0)}; performance_confidence={theme.get('performance_confidence',0)}; market_confidence={theme.get('market_confidence',0)}."
            refs=[]
        theme_counts[theme_name]=theme_counts.get(theme_name,0)+1
        # diversity safeguard for repeated non-event theme
        if theme_counts[theme_name]>max(2,round(target*0.25)) and not event and len(themes)>1:
            theme=_pick_theme(themes,"experiment",i+theme_counts[theme_name])
            theme_name=theme.get("theme","general")
            rationale+=" Diversity override."
        hour=DEFAULT_HOURS[day.weekday()]
        scheduled=datetime.combine(day,time(hour=hour,minute=10+(i*7)%40))
        fmt="carousel" if i%4==0 else ("reel" if i%7==0 else "photo")
        objective="shares" if event else ("reach" if lane!="proven" else "engagement")
        slot={
            "slot_key":f"{scheduled.date().isoformat()}-{i+1:03d}",
            "scheduled_for":scheduled.isoformat(),
            "theme":theme_name,
            "lane":lane,
            "format":fmt,
            "platform":"instagram",
            "objective":objective,
            "rationale":rationale,
            "media_query":theme_name,
            "creative_brief":{
                "theme":theme_name,
                "objective":objective,
                "format":fmt,
                "constraints":["use authentic profile media when available","avoid repetitive concepts","respect event context"],
                "generation_mode":"existing_media_or_fixed_comfy_workflow"
            },
            "research_refs":refs,
            "strategy_score":theme.get("priority_score",0.0),
        }
        slots.append(slot)
    return {"strategy":strategy,"slots":slots,"horizon_days":horizon_days,"generated_at":datetime.utcnow().isoformat()}

def persist_plan(db:Session, session:ContentSession, plan:dict)->list[EditorialSlot]:
    existing={x.slot_key:x for x in db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id)).all()}
    stored=[]
    for item in plan.get("slots",[]):
        slot=existing.get(item["slot_key"]) or EditorialSlot(session_id=session.id,profile_id=session.profile_id,slot_key=item["slot_key"])
        slot.status="PLANNED";slot.scheduled_for=datetime.fromisoformat(item["scheduled_for"])
        slot.theme=item["theme"];slot.lane=item["lane"];slot.format=item["format"];slot.platform=item["platform"]
        slot.objective=item["objective"];slot.rationale=item["rationale"];slot.media_query=item["media_query"]
        slot.creative_brief_json=json.dumps(item["creative_brief"],ensure_ascii=False)
        slot.research_refs_json=json.dumps(item["research_refs"],ensure_ascii=False)
        slot.strategy_score=float(item.get("strategy_score") or 0)
        db.add(slot);stored.append(slot)
    session.plan_json=json.dumps(plan,ensure_ascii=False)
    session.status="PLANNED"
    db.commit()
    return stored
