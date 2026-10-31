from __future__ import annotations
import os
from datetime import datetime
import httpx
from .base import Signal

class BraveRedditProvider:
    key="brave_reddit"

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
                        "q":f'site:reddit.com "{topic}"',
                        "freshness":"pw",
                        "country":region.upper(),
                        "search_lang":"en",
                        "count":per,
                        "safesearch":"moderate",
                        "text_decorations":"false",
                    },
                    timeout=30,
                )
                r.raise_for_status()
                rows=((r.json().get("web") or {}).get("results") or [])
                reddit=[]
                for x in rows:
                    url=str(x.get("url") or "")
                    if "reddit.com/" not in url:
                        continue
                    reddit.append({
                        "title":x.get("title"),
                        "url":url,
                        "description":x.get("description"),
                        "age":x.get("age"),
                    })
                if not reddit:
                    continue
                # Search-result count/recency is a weak community signal, so keep confidence below direct Reddit API.
                very_fresh=sum(
                    1 for x in reddit
                    if any(token in str(x.get("age") or "").lower() for token in ("minute","hour","1 day","2 day"))
                )
                score=min(100.0,12.0*len(reddit)+4.0*very_fresh)
                out.append(Signal(
                    source=self.key,
                    signal_type="community_discovery",
                    topic=topic,
                    summary=f"{len(reddit)} świeżych publicznych wyników Reddit znalezionych przez Brave Search w ostatnim tygodniu.",
                    source_url=str(reddit[0].get("url") or ""),
                    region=region,
                    score=round(score,2),
                    confidence=min(0.72,0.32+0.05*len(reddit)),
                    observed_at=datetime.utcnow(),
                    raw={"results":reddit[:6],"method":"Brave web search site:reddit.com; not Reddit Data API"},
                ))
            except Exception:
                continue
        return sorted(out,key=lambda x:x.score or 0,reverse=True)[:limit]
