from __future__ import annotations
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PerformanceSnapshot, ResearchSignal

def _safe(v, default=0.0):
    try:
        return float(v) if v is not None else default
    except Exception:
        return default

def _theme_key(text: str) -> str:
    t=(text or "").strip().lower()
    return " ".join(t.split())[:120] or "unknown"

def build_strategy(db: Session, profile_id: str, horizon_days: int=30) -> dict:
    now=datetime.utcnow()
    since=now-timedelta(days=120)
    signals=db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id==profile_id,
        ResearchSignal.observed_at>=since
    )).all()
    perf=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        PerformanceSnapshot.captured_at>=since
    )).all()

    theme_stats=defaultdict(lambda:{"samples":0,"views":[],"reach":[],"engagement":[],"saves":[],"shares":[],"follows":[]})
    for p in perf:
        key=_theme_key(p.theme)
        s=theme_stats[key]
        s["samples"]+=1
        if p.views is not None:s["views"].append(p.views)
        if p.reach is not None:s["reach"].append(p.reach)
        s["engagement"].append((_safe(p.likes)+2*_safe(p.comments)+3*_safe(p.shares)+3*_safe(p.saves)))
        if p.saves is not None:s["saves"].append(p.saves)
        if p.shares is not None:s["shares"].append(p.shares)
        if p.follows is not None:s["follows"].append(p.follows)

    ranked=[]
    for theme,s in theme_stats.items():
        n=s["samples"]
        views=median(s["views"]) if s["views"] else 0
        reach=median(s["reach"]) if s["reach"] else 0
        engagement=median(s["engagement"]) if s["engagement"] else 0
        saves=median(s["saves"]) if s["saves"] else 0
        shares=median(s["shares"]) if s["shares"] else 0
        confidence=min(1.0, n/6)
        performance_score=(0.35*math.log1p(views)+0.30*math.log1p(reach)+0.20*math.log1p(engagement)+0.10*math.log1p(saves)+0.05*math.log1p(shares))
        performance_score*=0.45+0.55*confidence
        ranked.append({"theme":theme,"samples":n,"performance_score":round(performance_score,4),"confidence":round(confidence,3)})

    market=defaultdict(lambda:{"score":0.0,"confidence":0.0,"sources":set(),"events":[]})
    for sig in signals:
        key=_theme_key(sig.topic)
        conf=max(0.0,min(1.0,_safe(sig.confidence,0.5)))
        score=max(0.0,_safe(sig.score,0.0))
        m=market[key]
        m["score"]+=score*conf
        m["confidence"]=max(m["confidence"],conf)
        m["sources"].add(sig.source)
        if sig.valid_from:
            m["events"].append(sig.valid_from.isoformat())

    candidates={}
    for r in ranked:
        candidates[r["theme"]]={
            "theme":r["theme"],"performance_score":r["performance_score"],
            "performance_confidence":r["confidence"],"market_score":0.0,
            "market_confidence":0.0,"sources":[],"events":[]
        }
    for theme,m in market.items():
        row=candidates.setdefault(theme,{"theme":theme,"performance_score":0.0,"performance_confidence":0.0,
                                          "market_score":0.0,"market_confidence":0.0,"sources":[],"events":[]})
        row["market_score"]=round(m["score"],4)
        row["market_confidence"]=round(m["confidence"],3)
        row["sources"]=sorted(m["sources"])
        row["events"]=sorted(m["events"])

    for row in candidates.values():
        # Market is important for topicality; owned performance dominates once confidence grows.
        owned_weight=0.65*row["performance_confidence"]
        market_weight=0.35+0.25*(1-row["performance_confidence"])
        exploration_bonus=0.75 if row["performance_confidence"]<0.34 else 0.0
        event_bonus=1.25 if row["events"] else 0.0
        row["priority_score"]=round(owned_weight*row["performance_score"] + market_weight*math.log1p(row["market_score"]) + exploration_bonus + event_bonus,4)

    ordered=sorted(candidates.values(),key=lambda x:x["priority_score"],reverse=True)

    recent=sorted([p for p in perf if p.published_at],key=lambda x:x.published_at)
    weekly_counts=defaultdict(int)
    for p in recent:
        iso=p.published_at.isocalendar()
        weekly_counts[(iso.year,iso.week)]+=1
    observed_freq=list(weekly_counts.values())
    baseline=round(median(observed_freq),1) if observed_freq else 4.0
    # With little history keep wider exploration; with enough history stay near observed optimum.
    sample_count=len(perf)
    if sample_count<8:
        recommended_per_week=max(3.0,min(7.0,baseline))
        confidence="low"
    else:
        recommended_per_week=max(2.0,min(14.0,baseline))
        confidence="medium" if sample_count<25 else "high"

    target_posts=max(1,round(horizon_days/7*recommended_per_week))
    proven=[x for x in ordered if x["performance_confidence"]>=0.5]
    adjacent=[x for x in ordered if 0<x["performance_confidence"]<0.5 or x["market_score"]>0]
    allocation={
        "proven": round(target_posts*0.60) if proven else 0,
        "adjacent": round(target_posts*0.25) if adjacent else round(target_posts*0.65),
    }
    allocation["experiments"]=max(1,target_posts-allocation["proven"]-allocation["adjacent"])

    return {
        "profile_id":profile_id,"generated_at":now.isoformat(),"horizon_days":horizon_days,
        "frequency":{"posts_per_week":recommended_per_week,"target_posts":target_posts,"confidence":confidence,
                     "basis":{"performance_snapshots":sample_count,"observed_weeks":len(observed_freq)}},
        "allocation":allocation,"themes":ordered[:50],
        "policy":{"objective":"maximize total account outcome while preserving diversity and exploration",
                  "notes":["Do not overreact to one viral post","Upcoming verified events may temporarily override baseline mix",
                           "Frequency recommendation is provisional until controlled experiments are available"]}
    }
