from __future__ import annotations
import json
from datetime import datetime
from sqlalchemy.orm import Session
from ..models import ResearchSignal
from .calendar_events import CalendarEventsProvider
from .reddit_api import RedditProvider
from .google_trends import GoogleTrendsProvider
from .tiktok_research import TikTokResearchProvider
from .tiktok_business_discovery import TikTokBusinessDiscoveryProvider
from .brave_web_trends import BraveWebTrendProvider
from .meta_performance import MetaPerformanceProvider
from .brave_news import BraveNewsProvider
from .brave_reddit import BraveRedditProvider
from .brave_tiktok import BraveTikTokProvider
from .serpapi_trending_now import SerpApiTrendingNowProvider
from .serpapi_trends import SerpApiTrendsProvider
from .serpapi_discovery import SerpApiDiscoveryProvider
from .gdelt_news import GdeltNewsProvider

PROVIDERS=[
    CalendarEventsProvider(),
    MetaPerformanceProvider(),
    GdeltNewsProvider(),
    BraveWebTrendProvider(),
    BraveNewsProvider(),
    BraveRedditProvider(),
    BraveTikTokProvider(),
    SerpApiTrendingNowProvider(),
    SerpApiTrendsProvider(),
    SerpApiDiscoveryProvider(),
    RedditProvider(),
    GoogleTrendsProvider(),
    TikTokBusinessDiscoveryProvider(),
    TikTokResearchProvider(),
]

def provider_statuses()->list[dict]:
    out=[]
    for p in PROVIDERS:
        try: available=bool(p.available())
        except Exception: available=False
        out.append({"key":p.key,"available":available})
    return out

def collect_research(db:Session,profile_id:str,topics:list[str],region:str="PL",limit_per_provider:int=20)->dict:
    created=[];errors=[];created_by_provider={}
    for provider in PROVIDERS:
        try:
            if not provider.available():
                continue
            if provider.key=="meta_performance":
                rows=provider.collect(topics,region,limit_per_provider,profile_id=profile_id)
            else:
                rows=provider.collect(topics,region,limit_per_provider)
            created_by_provider[provider.key]=len(rows)
            for s in rows:
                row=ResearchSignal(
                    profile_id=profile_id,source=s.source,signal_type=s.signal_type,topic=s.topic,
                    summary=s.summary,source_url=s.source_url,region=s.region,score=s.score,confidence=s.confidence,
                    observed_at=s.observed_at or datetime.utcnow(),valid_from=s.valid_from,valid_until=s.valid_until,
                    raw_json=json.dumps(s.raw or {},ensure_ascii=False)
                )
                db.add(row);created.append(row)
            db.commit()
        except Exception as exc:
            db.rollback();created_by_provider[provider.key]=0;errors.append({"provider":provider.key,"error":str(exc)})
    return {"profile_id":profile_id,"created":len(created),"created_by_provider":created_by_provider,
            "errors":errors,"providers":provider_statuses()}
