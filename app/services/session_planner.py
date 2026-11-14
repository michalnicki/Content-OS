from __future__ import annotations
import json
import os
from datetime import datetime, timedelta, time
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ContentSession, EditorialSlot, ResearchSignal
from .strategy_engine import build_strategy
from .time_utils import local_now
from . import profile_policy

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
    weighted=[]
    for lane,key in (("proven","proven"),("adjacent","adjacent"),("experiment","experiments")):
        count=max(0,int(allocation.get(key,0)))
        for i in range(count):
            weighted.append(((i+0.5)/max(1,count),lane))
    weighted.sort(key=lambda x:(x[0],{"proven":0,"adjacent":1,"experiment":2}.get(x[1],9)))
    seq=[lane for _,lane in weighted]
    if not seq:
        seq=["experiment"]*total
    if len(seq)<total:
        seq += ["experiment"]*(total-len(seq))
    return seq[:total]

def _schedule_days(target:int,horizon_days:int,weekly_targets:list[int]|None=None)->list[int]:
    if target<=0:
        return []
    if weekly_targets:
        days=[]
        week_start=0
        week_index=0
        while week_start<horizon_days:
            days_this=min(7,horizon_days-week_start)
            weekly=max(1,int(weekly_targets[min(week_index,len(weekly_targets)-1)]))
            count=weekly if days_this==7 else max(1,round(weekly*days_this/7))
            for i in range(count):
                offset=min(days_this-1,int(i*days_this/max(1,count)))
                days.append(week_start+offset)
            week_start+=7
            week_index+=1
        return days[:target]
    return [min(horizon_days-1,int(i*horizon_days/target)) for i in range(target)]

def _hours_for_day(count:int,weekday:int)->list[int]:
    if count<=1:
        return [DEFAULT_HOURS[weekday]]
    if count==2:
        return [11,20]
    if count==3:
        return [10,16,21]
    # Strategy currently caps around three/day, but keep deterministic support above it.
    return [max(8,min(22,8+round(i*14/max(1,count-1)))) for i in range(count)]

def _distributed_sequence(weights:dict[str,float],total:int,order:list[str])->list[str]:
    if total<=0:
        return []
    normalized={k:max(0.0,float(weights.get(k,0))) for k in order}
    total_weight=sum(normalized.values())
    if total_weight<=0:
        normalized={k:1.0/len(order) for k in order}
    else:
        normalized={k:v/total_weight for k,v in normalized.items()}
    raw={k:normalized[k]*total for k in order}
    counts={k:int(raw[k]) for k in order}
    remaining=total-sum(counts.values())
    for k in sorted(order,key=lambda x:(raw[x]-counts[x],-order.index(x)),reverse=True)[:remaining]:
        counts[k]+=1
    positioned=[]
    for k in order:
        count=counts[k]
        for i in range(count):
            positioned.append(((i+0.5)/max(1,count),order.index(k),k))
    positioned.sort()
    return [k for _,_,k in positioned][:total]

def _format_sequence(strategy:dict,total:int,allowed:list[str])->list[str]:
    allowed=[x for x in ["photo","carousel","reel"] if x in set(allowed)]
    if not allowed:
        allowed=["photo"]
    raw=((strategy.get("formats") or {}).get("mix") or {"photo":0.4,"carousel":0.3,"reel":0.3})
    mix={k:float(raw.get(k,0)) for k in allowed}
    return _distributed_sequence(mix,total,allowed)

def _timing_hours(strategy:dict,weekday:int,count:int)->list[int]:
    slots=((strategy.get("timing") or {}).get("slots") or [])
    reliable=[
        x for x in slots
        if int(x.get("weekday",-1))==weekday and int(x.get("samples",0))>=2
    ]
    reliable.sort(key=lambda x:(float(x.get("median_outcome",0)),int(x.get("samples",0))),reverse=True)
    hours=[]
    for item in reliable:
        hour=max(7,min(22,int(item.get("hour",18))+1))
        if hour not in hours:
            hours.append(hour)
        if len(hours)>=count:
            break
    fallback=_hours_for_day(count,weekday)
    for hour in fallback:
        if hour not in hours:
            hours.append(hour)
        if len(hours)>=count:
            break
    return sorted(hours[:count])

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
    request=json.loads(session.context_json or "{}") if session.kind=="content_run" else {}
    strategy=json.loads(session.plan_json or "{}").get("strategy") or build_strategy(db,session.profile_id,horizon_days)
    policy=profile_policy.get(db,session.profile_id)
    timezone_name=(policy.audience_timezone or policy.timezone) if policy else None
    start=(local_now(timezone_name)+timedelta(days=1)).replace(minute=0,second=0,microsecond=0)
    existing=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==session.profile_id,
        EditorialSlot.session_id!=session.id,
        EditorialSlot.scheduled_for>=start,
        EditorialSlot.status.notin_(["REVIEW_REJECTED","ERROR","CANCELLED"])
    ).order_by(EditorialSlot.scheduled_for.desc()).limit(1)).first()
    if request.get("start_date"):
        start=datetime.fromisoformat(request["start_date"])
    if request:
        from . import multi_profile
        _,coordination,_=multi_profile.evidence(db,session)
        if coordination:start=datetime.fromisoformat(coordination['start_date'])
    if not request and existing and existing.scheduled_for>=start:
        start=(existing.scheduled_for+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+timedelta(days=horizon_days)
    events=_event_map(db,session.profile_id,start,end)
    allowed=profile_policy.allowed_formats(db,session.profile_id)
    daily_cap=max(1,int(policy.daily_post_cap if policy else 3))
    target=min(int(request.get("target_count") or strategy["frequency"]["target_posts"]),horizon_days*daily_cap)
    lanes=_lane_sequence(strategy["allocation"],target)
    platform=profile_policy.effective_primary_platform(db,session.profile_id)
    if not platform:
        platform="unassigned"
    generation_mode=(policy.generation_mode if policy else "existing_media")
    production_allowed=list(allowed)
    if generation_mode=="fixed_comfy_workflow" and "reel" in production_allowed:
        reel_enabled=os.getenv("CONTENT_OS_AI_CREATOR_REEL_PIPELINE_ENABLED","").strip().lower() in {"1","true","yes"}
        if not reel_enabled:
            production_allowed=[x for x in production_allowed if x!="reel"]
    if request and not production_allowed:
        raise ValueError("No supported production format for this profile")
    formats=_format_sequence(strategy,target,production_allowed)
    is_ai_creator=bool(policy and policy.generation_mode=="fixed_comfy_workflow")
    default_tier="SFW_ACQUISITION" if is_ai_creator else "STANDARD"
    themes=strategy.get("themes",[])
    slots=[]
    occupied={}
    if request:
        from ..models import Post
        for moment in db.scalars(select(EditorialSlot.scheduled_for).where(EditorialSlot.profile_id==session.profile_id, EditorialSlot.session_id!=session.id, EditorialSlot.scheduled_for>=start, EditorialSlot.scheduled_for<end, EditorialSlot.post_id.is_(None), EditorialSlot.status.notin_(["CANCELLED","REVIEW_REJECTED"]))).all():
            occupied[moment.date()]=occupied.get(moment.date(),0)+1
        for moment in db.scalars(select(Post.publish_at).where(Post.profile_id==session.profile_id, Post.publish_at>=start, Post.publish_at<end)).all():
            occupied[moment.date()]=occupied.get(moment.date(),0)+1
    theme_counts={}
    day_indices=_schedule_days(
        target,horizon_days,None if request else (strategy.get("frequency") or {}).get("weekly_targets")
    )
    per_day={}
    for idx in day_indices:
        per_day[idx]=per_day.get(idx,0)+1
    used_on_day={}
    used_event_dates=set()
    for i,raw_day in enumerate(day_indices):
        day=(start+timedelta(days=raw_day)).date()
        if request and occupied.get(day,0)>=daily_cap:
            available=next(((start+timedelta(days=d)).date() for d in range(horizon_days) if occupied.get((start+timedelta(days=d)).date(),0)<daily_cap),None)
            if available is None:
                break
            day=available
        occupied[day]=occupied.get(day,0)+1
        lane=lanes[i]
        theme=_pick_theme(themes,lane,i)
        day_events=events.get(day,[])
        event=day_events[0] if day_events and day not in used_event_dates else None
        if event:
            used_event_dates.add(day)
        if event:
            theme_name=event.topic
            rationale=f"Zweryfikowane wydarzenie kalendarzowe: {event.topic}. Wykorzystać tylko, jeśli media i ton profilu są autentycznie dopasowane."
            refs=[event.id]
        else:
            theme_name=theme.get("theme","general")
            rationale=f"{lane}: priorytet strategii {theme.get('priority_score',0)}; performance_confidence={theme.get('performance_confidence',0)}; market_confidence={theme.get('market_confidence',0)}."
            refs=[int(x) for x in (theme.get("signal_ids") or [])[:8]]
        theme_counts[theme_name]=theme_counts.get(theme_name,0)+1
        # diversity safeguard for repeated non-event theme
        if theme_counts[theme_name]>max(2,round(target*0.25)) and not event and len(themes)>1:
            theme=_pick_theme(themes,"experiment",i+theme_counts[theme_name])
            theme_name=theme.get("theme","general")
            rationale+=" Diversity override."
        occurrence=used_on_day.get(raw_day,0)
        hours=_timing_hours(strategy,day.weekday(),per_day.get(raw_day,1))
        hour=hours[min(occurrence,len(hours)-1)]
        used_on_day[raw_day]=occurrence+1
        scheduled=datetime.combine(day,time(hour=hour,minute=10+(i*7)%40))
        fmt=formats[i] if i<len(formats) else "photo"
        objective="shares" if event else ("reach" if lane!="proven" else "engagement")
        slot={
            "slot_key":f"{scheduled.date().isoformat()}-{i+1:03d}",
            "scheduled_for":scheduled.isoformat(),
            "theme":theme_name,
            "lane":lane,
            "format":fmt,
            "platform":platform,
            "objective":objective,
            "content_tier":default_tier,
            "rationale":rationale,
            "media_query":theme_name,
            "creative_brief":{
                "operator_brief":session.goal if request else "",
                "theme":theme_name,
                "objective":objective,
                "format":fmt,
                "content_tier":default_tier,
                "constraints":["use authentic profile media when available","avoid repetitive concepts","respect event context"],
                "generation_mode":generation_mode
            },
            "research_refs":refs,
            "strategy_score":theme.get("priority_score",0.0),
        }
        slots.append(slot)
    plan = {
        "strategy":strategy,"slots":slots,"horizon_days":horizon_days,
        "policy":{"allowed_formats":allowed,"production_formats":production_allowed,"daily_post_cap":daily_cap,"primary_platform":platform,"generation_mode":generation_mode,"audience_timezone":timezone_name},
        "generated_at":local_now(timezone_name).isoformat()
    }
    if request:
        from . import multi_profile
        plan=multi_profile.coordinate_plan(db,session,plan)
    return plan

def persist_plan(db:Session, session:ContentSession, plan:dict)->list[EditorialSlot]:
    existing={x.slot_key:x for x in db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session.id)).all()}
    stored=[]
    for item in plan.get("slots",[]):
        if session.kind=="content_run" and item["slot_key"] in existing:
            stored.append(existing[item["slot_key"]]);continue
        slot=existing.get(item["slot_key"]) or EditorialSlot(session_id=session.id,profile_id=session.profile_id,slot_key=item["slot_key"])
        slot.campaign_id=session.campaign_id
        slot.status="PLANNED";slot.scheduled_for=datetime.fromisoformat(item["scheduled_for"])
        slot.theme=item["theme"];slot.lane=item["lane"];slot.format=item["format"];slot.platform=item["platform"]
        slot.objective=item["objective"];slot.content_tier=item.get("content_tier") or "STANDARD";slot.rationale=item["rationale"];slot.media_query=item["media_query"]
        slot.creative_brief_json=json.dumps(item["creative_brief"],ensure_ascii=False)
        slot.research_refs_json=json.dumps(item["research_refs"],ensure_ascii=False)
        slot.strategy_score=float(item.get("strategy_score") or 0)
        db.add(slot);stored.append(slot)
    session.plan_json=json.dumps(plan,ensure_ascii=False)
    session.status="PLANNED"
    db.commit()
    return stored
