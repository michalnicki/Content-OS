from __future__ import annotations
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AdCreative, AdPerformanceSnapshot, BusinessEvent, EditorialSlot, PerformanceSnapshot, Post, ProfilePolicy, ResearchSignal, ReviewFeedback
from ..research.trend_assessor import TREND_SIGNAL_TYPES, assess_trends
from . import profile_policy
from .time_utils import utc_naive_to_local

def _safe(v, default=0.0):
    try:
        return float(v) if v is not None else default
    except Exception:
        return default

def _theme_key(text: str) -> str:
    t=(text or "").strip().lower()
    return " ".join(t.split())[:120] or "unknown"


def _signal_freshness(sig: ResearchSignal, now: datetime) -> float:
    if sig.valid_until and sig.valid_until < now:
        return 0.0
    if sig.valid_from and sig.valid_from >= now:
        return 1.0
    age=max(0.0,(now-sig.observed_at).total_seconds()/86400.0)
    kind=(sig.signal_type or "").lower()
    if kind in {"news_momentum","rising_query","community_momentum","community_discovery","short_video_discovery"}:
        half_life=10.0
    elif kind in {"search_interest","synthesized_opportunity"}:
        half_life=21.0
    elif kind in {"public_holiday","calendar_event"}:
        half_life=90.0
    else:
        half_life=30.0
    return max(0.05,0.5 ** (age/half_life))

def _outcome(p: PerformanceSnapshot) -> float:
    engagement=_safe(p.likes)+2*_safe(p.comments)+3*_safe(p.shares)+3*_safe(p.saves)+4*_safe(p.follows)
    return _safe(p.views)+0.65*_safe(p.reach)+4.0*engagement

def _format_key(value: str) -> str:
    v=(value or "").strip().lower()
    if "carousel" in v:
        return "carousel"
    if "reel" in v:
        return "reel"
    return "photo"

def _trend_influence(status: str, confirmed: bool) -> float:
    # Strategy consumes the assessed Trend Engine state instead of independently
    # promoting raw provider scores. Unconfirmed evidence can still support
    # exploration, but cannot influence the plan like a corroborated trend.
    base={
        "BREAKOUT":1.00,
        "TRENDING":0.85,
        "RISING":0.65,
        "WATCH":0.25,
        "COOLING":-0.35,
        "NOT_TRENDING":0.0,
    }.get(str(status or "").upper(),0.0)
    if confirmed:
        return base
    status=str(status or "").upper()
    if status in {"BREAKOUT","TRENDING"}:
        return 0.0
    if status=="RISING":
        return base*0.40
    if status=="WATCH":
        return base*0.30
    if status=="COOLING":
        return base*0.50
    return 0.0

def build_strategy(db: Session, profile_id: str, horizon_days: int=30) -> dict:
    now=datetime.utcnow()
    since=now-timedelta(days=120)
    signals=db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id==profile_id,
        ResearchSignal.observed_at>=since
    )).all()
    policy=db.get(ProfilePolicy,profile_id)
    primary_platform=profile_policy.effective_primary_platform(db,profile_id)
    if not primary_platform:
        primary_platform=(policy.primary_platform if policy else "instagram").strip().lower()
    perf_raw=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        PerformanceSnapshot.platform==primary_platform,
        PerformanceSnapshot.captured_at>=since
    )).all()
    latest_perf={}
    for row in perf_raw:
        key=(row.platform,row.external_content_id)
        if key not in latest_perf or latest_perf[key].captured_at<row.captured_at:
            latest_perf[key]=row
    perf=list(latest_perf.values())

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

    latest_signals={}
    for sig in signals:
        dedupe_key=(sig.source,_theme_key(sig.topic),sig.valid_from.isoformat() if sig.valid_from else "")
        if dedupe_key not in latest_signals or latest_signals[dedupe_key].observed_at<sig.observed_at:
            latest_signals[dedupe_key]=sig

    market=defaultdict(lambda:{
        "score":0.0,"confidence":0.0,"sources":set(),"events":[],"signal_ids":set(),
        "status":"NOT_TRENDING","direction":"stable","confirmed":False,"influence":0.0,
    })
    region=(policy.region if policy else None) or None
    assessed=assess_trends(db,profile_id,window_days=120,region=region,limit=100)
    for trend in assessed.get("items") or []:
        key=_theme_key(trend.get("canonical_topic") or trend.get("topic"))
        m=market[key]
        m["score"]=max(m["score"],max(0.0,min(100.0,_safe(trend.get("trend_score"),0.0))))
        m["confidence"]=max(m["confidence"],max(0.0,min(1.0,_safe(trend.get("confidence"),0.0))))
        m["sources"].update(trend.get("sources") or [])
        m["signal_ids"].update(trend.get("signal_ids") or [])
        m["status"]=str(trend.get("status") or "NOT_TRENDING")
        m["direction"]=str(trend.get("direction") or "stable")
        m["confirmed"]=bool(trend.get("confirmed"))
        m["influence"]=_trend_influence(m["status"],m["confirmed"])

    # Calendar evidence remains a separate editorial-context bonus. It should
    # not inflate the 0..100 Trend Score or duplicate trend-provider evidence.
    for sig in latest_signals.values():
        if (sig.signal_type or "").lower() not in {"public_holiday","calendar_event"}:
            continue
        freshness=_signal_freshness(sig,now)
        if freshness<=0:
            continue
        key=_theme_key(sig.topic)
        m=market[key]
        m["sources"].add(sig.source)
        m["signal_ids"].add(sig.id)
        if sig.valid_from:
            m["events"].append(sig.valid_from.isoformat())

    feedback_scores=defaultdict(float)
    feedback_rows=db.scalars(select(ReviewFeedback).where(
        ReviewFeedback.profile_id==profile_id,
        ReviewFeedback.created_at>=since
    )).all()
    for fb in feedback_rows:
        slot=db.get(EditorialSlot,fb.slot_id)
        if not slot:
            continue
        delta={"APPROVE":1.0,"MORE_LIKE_THIS":1.5,"REJECT":-1.0,"MODIFY":-0.25,"MODIFY_CREATIVE":0.25}.get(fb.action,0.0)
        feedback_scores[_theme_key(slot.theme)]+=delta

    business_theme=defaultdict(lambda:{"events":0,"revenue":0.0,"paid_subs":0})
    business_rows=db.scalars(select(BusinessEvent).where(
        BusinessEvent.profile_id==profile_id,
        BusinessEvent.occurred_at>=since,
        BusinessEvent.post_id.is_not(None)
    )).all()
    post_cache={}
    for event in business_rows:
        post=post_cache.get(event.post_id)
        if post is None:
            post=db.get(Post,event.post_id)
            post_cache[event.post_id]=post
        if not post:
            continue
        key=_theme_key(post.category or post.title)
        row=business_theme[key]
        row["events"]+=int(event.quantity or 1)
        if event.amount is not None and str(event.currency or "USD").upper()=="USD":
            row["revenue"]+=float(event.amount or 0)
        if event.event_type=="PAID_SUB":
            row["paid_subs"]+=int(event.quantity or 1)

    paid_theme=defaultdict(lambda:{"samples":0,"spend":0.0,"revenue":0.0,"conversions":0,"clicks":0,"impressions":0})
    paid_rows=db.scalars(select(AdPerformanceSnapshot).where(
        AdPerformanceSnapshot.profile_id==profile_id,
        AdPerformanceSnapshot.captured_at>=since
    )).all()
    creative_cache={}
    paid_post_cache={}
    for snap in paid_rows:
        if not snap.creative_id:
            continue
        creative=creative_cache.get(snap.creative_id)
        if creative is None:
            creative=db.get(AdCreative,snap.creative_id)
            creative_cache[snap.creative_id]=creative
        if not creative or not creative.post_id:
            continue
        post=paid_post_cache.get(creative.post_id)
        if post is None:
            post=db.get(Post,creative.post_id)
            paid_post_cache[creative.post_id]=post
        if not post:
            continue
        key=_theme_key(post.category or post.title)
        row=paid_theme[key]
        row["samples"]+=1
        if str(snap.currency or "USD").upper()=="USD":
            row["spend"]+=float(snap.spend or 0)
            row["revenue"]+=float(snap.revenue or 0)
        row["conversions"]+=int(snap.conversions or 0)
        row["clicks"]+=int(snap.clicks or 0)
        row["impressions"]+=int(snap.impressions or 0)

    candidates={}
    for r in ranked:
        candidates[r["theme"]]={
            "theme":r["theme"],"performance_score":r["performance_score"],
            "performance_confidence":r["confidence"],"market_score":0.0,
            "market_confidence":0.0,"market_influence":0.0,"trend_status":"NOT_TRENDING",
            "trend_direction":"stable","trend_confirmed":False,
            "sources":[],"events":[],"signal_ids":[]
        }
    for theme,m in market.items():
        row=candidates.setdefault(theme,{"theme":theme,"performance_score":0.0,"performance_confidence":0.0,
                                          "market_score":0.0,"market_confidence":0.0,"market_influence":0.0,
                                          "trend_status":"NOT_TRENDING","trend_direction":"stable",
                                          "trend_confirmed":False,"sources":[],"events":[],"signal_ids":[]})
        row["market_score"]=round(max(0.0,min(100.0,m["score"])),2)
        row["market_confidence"]=round(m["confidence"],3)
        row["market_influence"]=round(m["influence"],3)
        row["trend_status"]=m["status"]
        row["trend_direction"]=m["direction"]
        row["trend_confirmed"]=m["confirmed"]
        row["sources"]=sorted(m["sources"])
        row["events"]=sorted(set(m["events"]))
        row["signal_ids"]=sorted(m["signal_ids"])

    for row in candidates.values():
        # Market is important for topicality; owned performance dominates once confidence grows.
        owned_weight=0.65*row["performance_confidence"]
        market_weight=0.35+0.25*(1-row["performance_confidence"])
        exploration_bonus=0.75 if row["performance_confidence"]<0.34 else 0.0
        event_bonus=1.25 if row["events"] else 0.0
        feedback=max(-4.0,min(4.0,feedback_scores.get(row["theme"],0.0)))
        row["feedback_score"]=feedback
        business=business_theme.get(row["theme"],{"events":0,"revenue":0.0,"paid_subs":0})
        business_confidence=min(1.0,float(business.get("events",0))/5.0)
        business_score=math.log1p(max(0.0,float(business.get("revenue",0.0))))+0.7*math.log1p(max(0,int(business.get("paid_subs",0))))
        row["business_score"]=round(business_score,4)
        row["business_confidence"]=round(business_confidence,3)
        paid=paid_theme.get(row["theme"],{"samples":0,"spend":0.0,"revenue":0.0,"conversions":0,"clicks":0,"impressions":0})
        paid_confidence=min(1.0,float(paid.get("samples",0))/8.0)
        spend=max(0.0,float(paid.get("spend",0.0)))
        paid_revenue=max(0.0,float(paid.get("revenue",0.0)))
        conversions=max(0,int(paid.get("conversions",0)))
        roas=(paid_revenue/spend) if spend>0 else 0.0
        cpa=(spend/conversions) if conversions>0 else 0.0
        paid_score=0.55*math.log1p(roas)+0.45*math.log1p(conversions)
        row["paid_score"]=round(paid_score,4)
        row["paid_confidence"]=round(paid_confidence,3)
        row["paid_roas"]=round(roas,3)
        row["paid_cpa"]=round(cpa,2)
        market_component=(
            row["market_influence"]
            * math.log1p(max(0.0,row["market_score"]))
            * max(0.0,row["market_confidence"])
        )
        row["market_component"]=round(market_component,4)
        row["priority_score"]=round(
            owned_weight*row["performance_score"]
            + market_weight*market_component
            + exploration_bonus + event_bonus + 0.35*feedback
            + 0.25*business_confidence*business_score
            + 0.20*paid_confidence*paid_score,
            4
        )

    ordered=sorted(candidates.values(),key=lambda x:x["priority_score"],reverse=True)

    recent=sorted([p for p in perf if p.published_at],key=lambda x:x.published_at)
    profile_timezone=(policy.audience_timezone or policy.timezone) if policy else None
    weekly=defaultdict(lambda:{"posts":0,"outcome":0.0})
    for p in recent:
        published_local=utc_naive_to_local(p.published_at,profile_timezone)
        iso=published_local.isocalendar()
        w=weekly[(iso.year,iso.week)]
        w["posts"]+=1
        w["outcome"]+=_outcome(p)
    observed_freq=[x["posts"] for x in weekly.values()]
    baseline=round(median(observed_freq),1) if observed_freq else 4.0
    by_frequency=defaultdict(list)
    for w in weekly.values():
        by_frequency[w["posts"]].append(w["outcome"])
    frequency_trials=[
        {"posts_per_week":freq,"weeks":len(vals),"median_total_outcome":round(median(vals),2)}
        for freq,vals in sorted(by_frequency.items())
    ]
    reliable=[x for x in frequency_trials if x["weeks"]>=2]
    best=max(reliable,key=lambda x:x["median_total_outcome"]) if reliable else None
    sample_count=len(perf)
    if best:
        recommended_per_week=float(best["posts_per_week"])
        confidence="high" if best["weeks"]>=4 and sample_count>=25 else "medium"
    elif sample_count<8:
        recommended_per_week=max(3.0,min(7.0,baseline))
        confidence="low"
    else:
        recommended_per_week=max(2.0,min(14.0,baseline))
        confidence="medium"
    # Frequency is actively explored; it is not a permanent user setting.
    recommended_per_week=max(1.0,min(21.0,recommended_per_week))
    weeks=max(1,math.ceil(horizon_days/7))
    base=max(1,int(round(recommended_per_week)))
    if confidence=="low":
        offsets=[0,2,-1,4,1]
    elif confidence=="medium":
        offsets=[0,1,0,-1,2]
    else:
        offsets=[0,0,1,0,-1]
    weekly_targets=[]
    for i in range(weeks):
        target=max(1,min(21,base+offsets[i%len(offsets)]))
        weekly_targets.append(target)
    # Avoid only testing one frequency when there is not enough history.
    if confidence=="low" and len(set(weekly_targets))==1 and weeks>1:
        weekly_targets[-1]=min(21,weekly_targets[-1]+2)

    format_stats=defaultdict(list)
    timing_stats=defaultdict(list)
    for p in recent:
        outcome=_outcome(p)
        format_stats[_format_key(p.format)].append(outcome)
        local_time=utc_naive_to_local(p.published_at,profile_timezone)
        hour_bucket=(local_time.hour//3)*3
        timing_stats[(local_time.weekday(),hour_bucket)].append(outcome)
    format_performance=[]
    for fmt in ("photo","carousel","reel"):
        vals=format_stats.get(fmt,[])
        format_performance.append({
            "format":fmt,
            "samples":len(vals),
            "median_outcome":round(median(vals),2) if vals else 0.0,
            "confidence":round(min(1.0,len(vals)/6),3),
        })
    reliable_formats=[x for x in format_performance if x["samples"]>=3]
    if reliable_formats:
        raw_weights={}
        floor=0.15
        total_score=sum(max(1.0,x["median_outcome"]) for x in reliable_formats)
        for x in format_performance:
            if x["samples"]>=3:
                raw_weights[x["format"]]=max(floor,min(0.70,max(1.0,x["median_outcome"])/max(1.0,total_score)))
            else:
                raw_weights[x["format"]]=floor
        weight_sum=sum(raw_weights.values())
        format_mix={k:round(v/weight_sum,4) for k,v in raw_weights.items()}
        format_confidence="medium" if sum(x["samples"] for x in reliable_formats)<30 else "high"
    else:
        format_mix={"photo":0.40,"carousel":0.30,"reel":0.30}
        format_confidence="low"

    timing_slots=[]
    for (weekday,hour),vals in timing_stats.items():
        timing_slots.append({
            "weekday":weekday,"hour":hour,"samples":len(vals),
            "median_outcome":round(median(vals),2),
            "confidence":round(min(1.0,len(vals)/4),3),
        })
    timing_slots.sort(key=lambda x:(x["samples"]>=2,x["median_outcome"],x["samples"]),reverse=True)

    full_weeks=horizon_days//7
    remainder=horizon_days%7
    target_posts=sum(weekly_targets[:full_weeks])
    if remainder:
        partial=weekly_targets[min(full_weeks,len(weekly_targets)-1)]
        target_posts+=max(1,round(partial*remainder/7))
    target_posts=max(1,target_posts)
    proven=[x for x in ordered if x["performance_confidence"]>=0.5]
    adjacent=[x for x in ordered if 0<x["performance_confidence"]<0.5 or x["market_influence"]>0 or x["events"]]
    allocation={
        "proven": round(target_posts*0.60) if proven else 0,
        "adjacent": round(target_posts*0.25) if adjacent else round(target_posts*0.65),
    }
    allocation["experiments"]=max(1,target_posts-allocation["proven"]-allocation["adjacent"])

    return {
        "profile_id":profile_id,"generated_at":now.isoformat(),"horizon_days":horizon_days,
        "frequency":{
            "posts_per_week":recommended_per_week,
            "target_posts":target_posts,
            "confidence":confidence,
            "weekly_targets":weekly_targets,
            "experiment_active":len(set(weekly_targets))>1,
            "basis":{"performance_snapshots":sample_count,"observed_weeks":len(observed_freq),"frequency_trials":frequency_trials}
        },
        "allocation":allocation,
        "formats":{"mix":format_mix,"confidence":format_confidence,"performance":format_performance},
        "timing":{"slots":timing_slots[:28],"confidence":"medium" if any(x["samples"]>=2 for x in timing_slots) else "low"},
        "themes":ordered[:50],
        "policy":{"objective":"maximize total account outcome while preserving diversity and exploration",
                  "notes":["Do not overreact to one viral post","Upcoming verified events may temporarily override baseline mix",
                           "Business/revenue signals are confidence-gated and cannot dominate from one conversion",
                           "Paid performance is confidence-gated and starts with a small strategy weight",
                           "Frequency recommendation is provisional until controlled experiments are available"]}
    }
