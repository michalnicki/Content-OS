from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timedelta
import json
import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    AdActionLog, AdCampaign, AdCreative, AdGroup, AdPerformanceSnapshot, AdPolicy, AdRecommendation,
    Asset, BusinessEvent, PerformanceSnapshot, Post, PostAsset
)

SAFE_TIERS={"STANDARD","SFW_ACQUISITION"}
BLOCKED_TEXT_TOKENS={
    "onlyfans","fanvue","ppv","custom content","customs","nude","nudes","nsfw",
    "explicit","18+","adult content","sexy content","buy my content"
}
BLOCKED_VISION_TOKENS={
    "nudity","nude","lingerie","underwear","sexual","suggestive","explicit","fetish"
}


def ensure_policy(db:Session,profile_id:str)->AdPolicy:
    row=db.get(AdPolicy,profile_id)
    if row:
        return row
    row=AdPolicy(
        profile_id=profile_id,enabled=True,mode="RECOMMEND",
        external_writes_enabled=False,currency="USD",
        max_daily_budget=50.0,max_test_daily_budget=20.0,
        max_daily_increase_pct=30.0,max_cpa=None,
        allowed_platforms_json='["meta","tiktok","google"]',
        ad_safe_required=True,
    )
    db.add(row);db.commit();db.refresh(row)
    return row


def policy_dict(row:AdPolicy)->dict:
    try: platforms=json.loads(row.allowed_platforms_json or "[]")
    except Exception: platforms=[]
    return {
        "profile_id":row.profile_id,"enabled":row.enabled,"mode":row.mode,
        "external_writes_enabled":row.external_writes_enabled,
        "currency":row.currency,"max_daily_budget":row.max_daily_budget,
        "max_test_daily_budget":row.max_test_daily_budget,
        "max_daily_increase_pct":row.max_daily_increase_pct,
        "max_cpa":row.max_cpa,"allowed_platforms":platforms,
        "ad_safe_required":row.ad_safe_required,
    }


def _asset_vision(asset:Asset|None)->dict:
    if not asset: return {}
    try: tags=json.loads(asset.tags or "{}")
    except Exception: return {}
    return tags.get("vision") if isinstance(tags,dict) and isinstance(tags.get("vision"),dict) else {}


def policy_gate(db:Session,profile_id:str,post:Post|None,asset:Asset|None,copy:str="",cta:str="",landing_url:str="",content_tier:str|None=None)->dict:
    reasons=[]
    tier=(content_tier or (post.content_tier if post else "STANDARD") or "STANDARD")
    if tier not in SAFE_TIERS:
        reasons.append(f"content_tier:{tier}")
    text=" ".join([copy or "",cta or "",landing_url or ""]).casefold()
    hits=sorted(x for x in BLOCKED_TEXT_TOKENS if x in text)
    if hits:
        reasons.append("restricted_text:"+",".join(hits[:6]))
    vision=_asset_vision(asset)
    vision_text=" ".join(
        [str(vision.get("subject",""))]
        +[str(x) for x in (vision.get("tags") or [])]
        +[str(x) for x in (vision.get("issues") or [])]
    ).casefold()
    vision_hits=sorted(x for x in BLOCKED_VISION_TOKENS if x in vision_text)
    if vision_hits:
        reasons.append("visual_risk:"+",".join(vision_hits[:6]))
    if not post and not asset:
        reasons.append("missing_source")
    return {
        "ad_safe":not reasons,
        "status":"SAFE" if not reasons else "BLOCKED",
        "reasons":reasons,
        "content_tier":tier,
        "policy_version":1,
        "note":"Conservative preflight only; platform review remains authoritative.",
    }


def create_creative(db:Session,profile_id:str,platform:str,post_id:int|None=None,asset_id:int|None=None,
                    content_tier:str="STANDARD",copy:str="",cta:str="",landing_url:str="")->dict:
    post=db.get(Post,post_id) if post_id else None
    if post and post.profile_id!=profile_id:
        raise ValueError("Post does not belong to profile")
    asset=db.get(Asset,asset_id) if asset_id else None
    if asset and asset.profile_id!=profile_id:
        raise ValueError("Asset does not belong to profile")
    if post and content_tier=="STANDARD":
        content_tier=post.content_tier or content_tier
    gate=policy_gate(db,profile_id,post,asset,copy,cta,landing_url,content_tier)
    row=AdCreative(
        profile_id=profile_id,platform=platform,post_id=post_id,asset_id=asset_id,
        content_tier=content_tier,status="DRAFT",
        ad_safe_status=gate["status"],policy_gate_json=json.dumps(gate,ensure_ascii=False),
        copy=copy,cta=cta,landing_url=landing_url,
    )
    db.add(row);db.commit();db.refresh(row)
    return creative_dict(row)


def creative_dict(row:AdCreative)->dict:
    try: gate=json.loads(row.policy_gate_json or "{}")
    except Exception: gate={}
    return {
        "id":row.id,"profile_id":row.profile_id,"platform":row.platform,
        "post_id":row.post_id,"asset_id":row.asset_id,"content_tier":row.content_tier,
        "status":row.status,"ad_safe_status":row.ad_safe_status,"policy_gate":gate,
        "copy":row.copy,"cta":row.cta,"landing_url":row.landing_url,
        "created_at":row.created_at,
    }


def record_performance(db:Session,profile_id:str,**kwargs)->dict:
    row=AdPerformanceSnapshot(profile_id=profile_id,**kwargs)
    db.add(row);db.commit();db.refresh(row)
    return {
        "id":row.id,"profile_id":row.profile_id,"platform":row.platform,
        "campaign_id":row.campaign_id,"creative_id":row.creative_id,
        "impressions":row.impressions,"clicks":row.clicks,"spend":row.spend,
        "conversions":row.conversions,"revenue":row.revenue,"currency":row.currency,
        "captured_at":row.captured_at,
    }


def _organic_by_post(db:Session,profile_id:str,since:datetime)->dict[int,dict]:
    rows=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        PerformanceSnapshot.captured_at>=since,
        PerformanceSnapshot.post_id.is_not(None)
    )).all()
    out=defaultdict(lambda:{"views":0,"reach":0,"saves":0,"shares":0,"follows":0,"samples":0})
    for r in rows:
        row=out[int(r.post_id)]
        for key in ("views","reach","saves","shares","follows"):
            row[key]+=int(getattr(r,key) or 0)
        row["samples"]+=1
    return out


def _revenue_by_post(db:Session,profile_id:str,since:datetime)->dict[int,float]:
    rows=db.scalars(select(BusinessEvent).where(
        BusinessEvent.profile_id==profile_id,
        BusinessEvent.occurred_at>=since,
        BusinessEvent.post_id.is_not(None),
        BusinessEvent.amount.is_not(None),
        BusinessEvent.currency=="USD"
    )).all()
    out=defaultdict(float)
    for r in rows:
        out[int(r.post_id)]+=float(r.amount or 0)
    return out


def _latest_asset_id(db:Session,post_id:int)->int|None:
    row=db.scalar(select(PostAsset).where(PostAsset.post_id==post_id).order_by(PostAsset.position).limit(1))
    return int(row.asset_id) if row else None


def generate_recommendations(db:Session,profile_id:str,days:int=30,limit:int=12,platform:str="meta")->dict:
    policy=ensure_policy(db,profile_id)
    if not policy.enabled:
        return {"profile_id":profile_id,"created":[],"candidates":[],"reason":"ads_disabled"}
    try: allowed_platforms=json.loads(policy.allowed_platforms_json or "[]")
    except Exception: allowed_platforms=[]
    if platform not in allowed_platforms:
        return {"profile_id":profile_id,"created":[],"candidates":[],"reason":"platform_not_allowed"}
    since=datetime.utcnow()-timedelta(days=max(7,min(days,365)))
    organic=_organic_by_post(db,profile_id,since)
    revenue=_revenue_by_post(db,profile_id,since)
    posts=db.scalars(select(Post).where(
        Post.profile_id==profile_id,
        Post.status.in_(["PUBLISHED","ANALYZED"])
    ).order_by(Post.published_at.desc(),Post.id.desc()).limit(250)).all()
    candidates=[]
    for post in posts:
        stats=organic.get(post.id,{})
        views=int(stats.get("views",0)); saves=int(stats.get("saves",0)); shares=int(stats.get("shares",0)); follows=int(stats.get("follows",0))
        rev=float(revenue.get(post.id,0.0))
        asset_id=_latest_asset_id(db,post.id)
        asset=db.get(Asset,asset_id) if asset_id else None
        if platform in {"meta","tiktok"} and not asset:
            continue
        if not any([views,saves,shares,follows,rev]):
            continue
        gate=policy_gate(db,profile_id,post,asset,post.caption,"","",post.content_tier)
        if policy.ad_safe_required and not gate["ad_safe"]:
            continue
        engagement_value=saves*3+shares*4+follows*5
        quality=(float(asset.ai_score or 0)/100.0) if asset else 0.0
        score=math.log1p(max(0,views))+0.25*math.log1p(engagement_value)+0.8*math.log1p(rev)+0.35*quality
        candidates.append({
            "post_id":post.id,"asset_id":asset_id,"theme":post.category or post.title,
            "format":post.format,"content_tier":post.content_tier,
            "views":views,"saves":saves,"shares":shares,"follows":follows,
            "revenue_usd":round(rev,2),"score":round(score,4),"policy_gate":gate,
        })
    candidates.sort(key=lambda x:x["score"],reverse=True)
    created=[]
    existing_post_ids={x for x in db.scalars(select(AdRecommendation.post_id).where(
        AdRecommendation.profile_id==profile_id,
        AdRecommendation.status=="PENDING",
        AdRecommendation.recommendation_type=="TEST_CREATIVE"
    )).all() if x is not None}
    for row in candidates[:max(1,min(limit,50))]:
        if row["post_id"] in existing_post_ids:
            continue
        budget=min(float(policy.max_test_daily_budget or 0),float(policy.max_daily_budget or 0))
        proposed={
            "platform":platform,"daily_budget":round(budget,2),"duration_days":3,
            "objective":"TRAFFIC","post_id":row["post_id"],"asset_id":row["asset_id"],
            "requires_human_approval":policy.mode in {"RECOMMEND","APPROVE"},
            "external_write_allowed":bool(policy.external_writes_enabled),
        }
        rationale=(
            f"Organic candidate score {row['score']:.2f}; "
            f"{row['views']} views, {row['saves']} saves, {row['shares']} shares, "
            f"USD {row['revenue_usd']:.2f} attributed revenue. Passed conservative ad-safe gate."
        )
        rec=AdRecommendation(
            profile_id=profile_id,platform=platform,post_id=row["post_id"],
            recommendation_type="TEST_CREATIVE",status="PENDING",score=row["score"],
            rationale=rationale,proposed_json=json.dumps(proposed,ensure_ascii=False),
            evidence_json=json.dumps(row,ensure_ascii=False),
        )
        db.add(rec);db.flush();created.append(rec.id)
    db.commit()
    return {"profile_id":profile_id,"created":created,"candidates":candidates[:limit]}


def list_recommendations(db:Session,profile_id:str,status:str|None=None,limit:int=50)->list[dict]:
    stmt=select(AdRecommendation).where(AdRecommendation.profile_id==profile_id).order_by(AdRecommendation.created_at.desc()).limit(limit)
    if status:
        stmt=stmt.where(AdRecommendation.status==status)
    rows=db.scalars(stmt).all()
    out=[]
    for r in rows:
        try: proposed=json.loads(r.proposed_json or "{}")
        except Exception: proposed={}
        try: evidence=json.loads(r.evidence_json or "{}")
        except Exception: evidence={}
        out.append({
            "id":r.id,"profile_id":r.profile_id,"platform":r.platform,"post_id":r.post_id,
            "creative_id":r.creative_id,"recommendation_type":r.recommendation_type,
            "status":r.status,"score":r.score,"rationale":r.rationale,
            "proposed":proposed,"evidence":evidence,"created_at":r.created_at,"decided_at":r.decided_at,
        })
    return out


def decide_recommendation(db:Session,recommendation_id:int,decision:str,note:str="")->dict:
    row=db.get(AdRecommendation,recommendation_id)
    if not row:
        raise RuntimeError("Ad recommendation not found")
    if row.status!="PENDING":
        raise ValueError("Recommendation already decided")
    policy=ensure_policy(db,row.profile_id)
    row.status="APPROVED" if decision=="APPROVE" else "REJECTED"
    row.decided_at=datetime.utcnow()
    db.add(row)

    campaign_id=None
    group_id=None
    creative_id=None
    if decision=="APPROVE":
        try: proposed=json.loads(row.proposed_json or "{}")
        except Exception: proposed={}
        post=db.get(Post,row.post_id) if row.post_id else None
        asset_id=proposed.get("asset_id")
        asset=db.get(Asset,int(asset_id)) if asset_id else None
        gate=policy_gate(db,row.profile_id,post,asset,post.caption if post else "","","",post.content_tier if post else "STANDARD")
        if policy.ad_safe_required and not gate["ad_safe"]:
            row.status="BLOCKED"
            db.add(row);db.commit()
            raise ValueError("Recommendation no longer passes ad-safe policy gate")
        budget=min(float(proposed.get("daily_budget") or 0),float(policy.max_test_daily_budget or 0),float(policy.max_daily_budget or 0))
        campaign=AdCampaign(
            profile_id=row.profile_id,platform=row.platform,
            name=f"Content OS test · {post.category or post.title or ('post '+str(post.id)) if post else 'creative'}",
            objective=str(proposed.get("objective") or "TRAFFIC"),status="DRAFT",
            daily_budget=budget,currency=policy.currency,
        )
        db.add(campaign);db.flush()
        group=AdGroup(
            campaign_id=campaign.id,profile_id=row.profile_id,
            name="AI recommended test",status="DRAFT",daily_budget=budget,
            targeting_json=json.dumps({"source":"content_os","profile_id":row.profile_id},ensure_ascii=False),
        )
        db.add(group);db.flush()
        creative=AdCreative(
            profile_id=row.profile_id,campaign_id=campaign.id,group_id=group.id,
            post_id=post.id if post else None,asset_id=asset.id if asset else None,
            platform=row.platform,content_tier=post.content_tier if post else "STANDARD",
            status="DRAFT",ad_safe_status=gate["status"],
            policy_gate_json=json.dumps(gate,ensure_ascii=False),
            copy=post.caption if post else "",cta="",landing_url="",
        )
        db.add(creative);db.flush()
        row.creative_id=creative.id
        db.add(row)
        campaign_id=campaign.id;group_id=group.id;creative_id=creative.id

    action=AdActionLog(
        profile_id=row.profile_id,platform=row.platform,entity_type="recommendation",
        entity_id=str(row.id),action=decision,actor="human",
        status=row.status,
        before_json="{}",
        after_json=json.dumps({"campaign_id":campaign_id,"group_id":group_id,"creative_id":creative_id},ensure_ascii=False),
        reason=note or row.rationale,
    )
    db.add(action)
    external_action="NOT_EXECUTED"
    if decision=="APPROVE" and policy.external_writes_enabled:
        external_action="CONNECTOR_NOT_IMPLEMENTED"
    db.commit()
    return {"id":row.id,"status":row.status,"campaign_id":campaign_id,"group_id":group_id,
            "creative_id":creative_id,"external_action":external_action}


def summary(db:Session,profile_id:str,days:int=30)->dict:
    policy=ensure_policy(db,profile_id)
    since=datetime.utcnow()-timedelta(days=max(1,min(days,365)))
    perf=db.scalars(select(AdPerformanceSnapshot).where(
        AdPerformanceSnapshot.profile_id==profile_id,
        AdPerformanceSnapshot.captured_at>=since
    )).all()
    impressions=sum(int(x.impressions or 0) for x in perf)
    clicks=sum(int(x.clicks or 0) for x in perf)
    spend=sum(float(x.spend or 0) for x in perf if str(x.currency or "USD").upper()==policy.currency.upper())
    conversions=sum(int(x.conversions or 0) for x in perf)
    revenue=sum(float(x.revenue or 0) for x in perf if str(x.currency or "USD").upper()==policy.currency.upper())
    ctr=(clicks/impressions*100) if impressions else 0.0
    cpc=(spend/clicks) if clicks else 0.0
    cpa=(spend/conversions) if conversions else 0.0
    roas=(revenue/spend) if spend else 0.0
    pending=db.scalar(select(func.count()).select_from(AdRecommendation).where(
        AdRecommendation.profile_id==profile_id,AdRecommendation.status=="PENDING"
    )) or 0
    creatives=db.scalars(select(AdCreative).where(AdCreative.profile_id==profile_id).order_by(AdCreative.created_at.desc()).limit(20)).all()
    return {
        "profile_id":profile_id,"policy":policy_dict(policy),
        "metrics":{"impressions":impressions,"clicks":clicks,"spend":round(spend,2),
                   "conversions":conversions,"revenue":round(revenue,2),
                   "ctr":round(ctr,2),"cpc":round(cpc,2),"cpa":round(cpa,2),"roas":round(roas,2)},
        "pending_recommendations":int(pending),
        "recent_creatives":[creative_dict(x) for x in creatives],
        "external_connectors":{"meta":"not_connected","tiktok":"not_connected","google":"not_connected"},
    }
