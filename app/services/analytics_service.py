from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session

from ..models import BusinessEvent, EditorialSlot, PerformanceSnapshot, Post, PostAsset, ProfilePolicy, ResearchSignal
from . import strategy_engine
from .time_utils import local_now, utc_naive_to_local

def _sum(rows,field):
    return sum(int(getattr(x,field) or 0) for x in rows)

def _avg(rows,field):
    vals=[int(getattr(x,field)) for x in rows if getattr(x,field) is not None]
    return round(sum(vals)/len(vals),1) if vals else 0

def build_analytics(db:Session,profile_id:str,days:int=90)->dict:
    now=datetime.utcnow()
    since=now-timedelta(days=days)
    rows=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        or_(
            PerformanceSnapshot.published_at>=since,
            and_(PerformanceSnapshot.published_at.is_(None),PerformanceSnapshot.captured_at>=since)
        )
    ).order_by(PerformanceSnapshot.captured_at)).all()
    # Keep latest snapshot per external content so totals are not double-counted.
    latest={}
    for row in rows:
        key=(row.platform,row.external_content_id)
        if key not in latest or latest[key].captured_at<row.captured_at:
            latest[key]=row
    posts=list(latest.values())
    themes=defaultdict(lambda:{"posts":0,"views":[],"reach":[],"engagement":[],"saves":[],"shares":[]})
    for p in posts:
        key=(p.theme or "unknown")[:120]
        t=themes[key];t["posts"]+=1
        if p.views is not None:t["views"].append(p.views)
        if p.reach is not None:t["reach"].append(p.reach)
        t["engagement"].append((p.likes or 0)+2*(p.comments or 0)+3*(p.shares or 0)+3*(p.saves or 0))
        if p.saves is not None:t["saves"].append(p.saves)
        if p.shares is not None:t["shares"].append(p.shares)
    theme_rows=[]
    for theme,t in themes.items():
        theme_rows.append({
            "theme":theme,"posts":t["posts"],
            "median_views":round(median(t["views"]),1) if t["views"] else 0,
            "median_reach":round(median(t["reach"]),1) if t["reach"] else 0,
            "median_engagement":round(median(t["engagement"]),1) if t["engagement"] else 0,
            "median_saves":round(median(t["saves"]),1) if t["saves"] else 0,
            "median_shares":round(median(t["shares"]),1) if t["shares"] else 0,
        })
    theme_rows.sort(key=lambda x:(x["median_views"]+x["median_reach"]+x["median_engagement"]),reverse=True)


    # Rank only real, latest measured snapshots; preserve unavailable metrics as NULL.
    # Link to the canonical Post/Asset only when the snapshot belongs to this profile.
    post_ids={row.post_id for row in posts if row.post_id is not None}
    post_lookup={}
    thumbnails={}
    if post_ids:
        post_lookup={p.id:p for p in db.scalars(
            select(Post).where(Post.profile_id==profile_id,Post.id.in_(post_ids))
        )}
        links=db.scalars(select(PostAsset).where(
            PostAsset.post_id.in_(post_lookup.keys())
        ).order_by(PostAsset.post_id,PostAsset.position,PostAsset.asset_id)).all() if post_lookup else []
        for link in links:
            thumbnails.setdefault(link.post_id,link.asset_id)

    def content_sort_key(row):
        interactions=sum(int(value or 0) for value in
                         (row.likes,row.comments,row.shares,row.saves))
        return (row.views is not None,int(row.views or 0),
                row.reach is not None,int(row.reach or 0),interactions)

    measured=[row for row in posts if any(value is not None for value in
             (row.views,row.reach,row.likes,row.comments,row.shares,row.saves))]
    top_content=[]
    for row in sorted(measured,key=content_sort_key,reverse=True)[:20]:
        linked=post_lookup.get(row.post_id)
        top_content.append({
            "post_id":linked.id if linked else None,
            "asset_id":thumbnails.get(linked.id) if linked else None,
            "title":(linked.title if linked and linked.title else row.theme) or "Opublikowana treść",
            "platform":row.platform,
            "format":row.format or (linked.format if linked else ""),
            "published_at":row.published_at.isoformat() if row.published_at else None,
            "metrics":{
                "views":row.views,"reach":row.reach,"likes":row.likes,
                "comments":row.comments,"shares":row.shares,"saves":row.saves
            },
        })

    policy=db.get(ProfilePolicy,profile_id)
    profile_timezone=(policy.audience_timezone or policy.timezone) if policy else None
    weekly=defaultdict(lambda:{"posts":0,"views":0,"reach":0})
    for p in posts:
        d=p.published_at or p.captured_at
        if p.published_at:
            d=utc_naive_to_local(d,profile_timezone)
        iso=d.isocalendar()
        key=f"{iso.year}-W{iso.week:02d}"
        weekly[key]["posts"]+=1
        weekly[key]["views"]+=int(p.views or 0)
        weekly[key]["reach"]+=int(p.reach or 0)
    weekly_rows=[{"week":k,**v} for k,v in sorted(weekly.items())]

    local=local_now(profile_timezone)
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.scheduled_for>=local,
        EditorialSlot.scheduled_for<=local+timedelta(days=90)
    ).order_by(EditorialSlot.scheduled_for)).all()
    upcoming=defaultdict(int)
    for slot in slots:upcoming[slot.status]+=1
    coverage_days=max(0,(slots[-1].scheduled_for-local).days) if slots else 0
    try:
        strategy=strategy_engine.build_strategy(db,profile_id,30)
        strategy_summary={
            "posts_per_week":strategy["frequency"]["posts_per_week"],
            "target_posts":strategy["frequency"]["target_posts"],
            "frequency_confidence":strategy["frequency"]["confidence"],
            "frequency_experiment_active":strategy["frequency"].get("experiment_active",False),
            "weekly_targets":strategy["frequency"].get("weekly_targets",[]),
            "frequency_trials":(strategy["frequency"].get("basis") or {}).get("frequency_trials",[]),
            "format_mix":(strategy.get("formats") or {}).get("mix",{}),
            "format_confidence":(strategy.get("formats") or {}).get("confidence","low"),
            "format_performance":(strategy.get("formats") or {}).get("performance",[]),
            "timing_slots":(strategy.get("timing") or {}).get("slots",[])[:8],
            "timing_confidence":(strategy.get("timing") or {}).get("confidence","low"),
            "top_themes":[
                {
                    "theme":x.get("theme"),
                    "score":x.get("priority_score"),
                    "performance_score":x.get("performance_score"),
                    "performance_confidence":x.get("performance_confidence"),
                    "market_score":x.get("market_score"),
                    "market_confidence":x.get("market_confidence"),
                    "market_influence":x.get("market_influence"),
                    "trend_status":x.get("trend_status"),
                    "trend_direction":x.get("trend_direction"),
                    "trend_confirmed":x.get("trend_confirmed"),
                    "feedback_score":x.get("feedback_score"),
                    "sources":x.get("sources") or [],
                    "events":x.get("events") or [],
                }
                for x in (strategy.get("themes") or [])[:5]
            ],
        }
    except Exception:
        strategy_summary={}


    business_rows=db.scalars(select(BusinessEvent).where(
        BusinessEvent.profile_id==profile_id,
        BusinessEvent.occurred_at>=since
    ).order_by(BusinessEvent.occurred_at)).all()
    funnel=defaultdict(int)
    revenue_by_currency=defaultdict(float)
    revenue_by_tier=defaultdict(float)
    for event in business_rows:
        funnel[event.event_type]+=int(event.quantity or 1)
        if event.amount is not None:
            revenue_by_currency[event.currency or "USD"]+=float(event.amount or 0)
            revenue_by_tier[event.content_tier or "STANDARD"]+=float(event.amount or 0)
    total_views=_sum(posts,"views")
    usd_revenue=round(revenue_by_currency.get("USD",0.0),2)
    revenue_per_1000_views=round((usd_revenue/total_views)*1000,2) if total_views>0 and usd_revenue>0 else 0.0

    signal_rows=db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id==profile_id,
        ResearchSignal.observed_at>=now-timedelta(days=14)
    ).order_by(ResearchSignal.observed_at.desc())).all()
    latest_signals={}
    for signal in signal_rows:
        key=(
            str(signal.source or "").strip().casefold(),
            " ".join(str(signal.topic or "").split()).strip().casefold(),
            signal.valid_from.isoformat() if signal.valid_from else "",
        )
        if key not in latest_signals:
            latest_signals[key]=signal
    signals=sorted(
        latest_signals.values(),
        key=lambda s:(
            float(s.score) if s.score is not None else -1.0,
            s.observed_at,
        ),
        reverse=True,
    )[:12]

    return {
        "profile_id":profile_id,"window_days":days,
        "kpis":{
            "measured_posts":len(posts),
            "views":_sum(posts,"views"),
            "reach":_sum(posts,"reach"),
            "likes":_sum(posts,"likes"),
            "comments":_sum(posts,"comments"),
            "shares":_sum(posts,"shares"),
            "saves":_sum(posts,"saves"),
            "avg_views":_avg(posts,"views"),
            "avg_reach":_avg(posts,"reach"),
        },
        "top_content":top_content,
        "top_themes":theme_rows[:10],
        "weekly":weekly_rows if days>90 else weekly_rows[-12:],
        "upcoming_status":dict(upcoming),
        "calendar_coverage_days":coverage_days,
        "strategy":strategy_summary,
        "signals":[{"source":s.source,"topic":s.topic,"score":s.score,"confidence":s.confidence,
                    "valid_from":s.valid_from,"observed_at":s.observed_at,"summary":s.summary} for s in signals],
        "business":{
            "events":len(business_rows),
            "funnel":dict(funnel),
            "revenue_by_currency":{k:round(v,2) for k,v in revenue_by_currency.items()},
            "revenue_by_tier":{k:round(v,2) for k,v in revenue_by_tier.items()},
            "revenue_per_1000_views_usd":revenue_per_1000_views,
        },
    }
