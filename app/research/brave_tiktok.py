from __future__ import annotations
import os
from datetime import datetime
import httpx
from .base import Signal

class BraveTikTokProvider:
    key="brave_tiktok"

    def available(self)->bool:
        return bool(os.getenv("BRAVE_SEARCH_API_KEY","").strip())

    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        key=os.getenv("BRAVE_SEARCH_API_KEY","").strip()
        if not key:
            raise RuntimeError("Brak BRAVE_SEARCH_API_KEY")
        headers={"X-Subscription-Token":key,"Accept":"application/json"}
        out=[]
        seeds=[x.strip()[:120] for x in topics if x.strip()][:8]
        per=max(3,min(10,limit//max(1,len(seeds))))
        for topic in seeds:
            try:
                r=httpx.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    headers=headers,
                    params={
                        "q":f'site:tiktok.com "{topic}"',
                        "freshness":"pw",
                        "country":region.upper(),
                        "count":per,
                        "safesearch":"moderate",
                        "text_decorations":"false",
                    },
                    timeout=30,
                )
                r.raise_for_status()
                rows=((r.json().get("web") or {}).get("results") or [])
                hits=[]
                for x in rows:
                    url=str(x.get("url") or "")
                    if "tiktok.com/" not in url:
                        continue
                    hits.append({
                        "title":x.get("title"),
                        "url":url,
                        "description":x.get("description"),
                        "age":x.get("age"),
                    })
                if not hits:
                    continue
                very_fresh=sum(
                    1 for x in hits
                    if any(token in str(x.get("age") or "").lower() for token in ("minute","hour","1 day","2 day"))
                )
                # This is discovery from a web index, NOT TikTok engagement telemetry.
                # Keep confidence deliberately below direct platform/owned data.
                score=min(100.0,10.0*len(hits)+3.0*very_fresh)
                out.append(Signal(
                    source=self.key,
                    signal_type="short_video_discovery",
                    topic=topic,
                    summary=f"{len(hits)} świeżych publicznych wyników TikTok znalezionych przez Brave Search w ostatnim tygodniu.",
                    source_url=str(hits[0].get("url") or ""),
                    region=region,
                    score=round(score,2),
                    confidence=min(0.62,0.28+0.04*len(hits)),
                    observed_at=datetime.utcnow(),
                    raw={
                        "results":hits[:6],
                        "method":"Brave web search site:tiktok.com; not TikTok Research API",
                        "limitation":"No direct TikTok view/like/share counts are inferred from search results.",
                    },
                ))
            except Exception:
                continue
        return sorted(out,key=lambda x:x.score or 0,reverse=True)[:limit]
