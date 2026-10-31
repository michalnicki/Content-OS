from __future__ import annotations
import os
from datetime import datetime
import httpx
from .base import Signal

class BraveNewsProvider:
    key="brave_news"
    def available(self)->bool:
        return bool(os.getenv("BRAVE_SEARCH_API_KEY","").strip())
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        key=os.getenv("BRAVE_SEARCH_API_KEY","").strip()
        if not key:raise RuntimeError("Brak BRAVE_SEARCH_API_KEY")
        headers={"X-Subscription-Token":key,"Accept":"application/json"}
        out=[]
        per=max(3,min(10,limit//max(1,len(topics[:8]))))
        for topic in topics[:8]:
            r=httpx.get(
                "https://api.search.brave.com/res/v1/news/search",
                headers=headers,
                params={"q":topic,"freshness":"pw","country":region.upper(),"search_lang":"pl","count":per,"safesearch":"moderate"},
                timeout=30,
            )
            r.raise_for_status()
            rows=r.json().get("results") or []
            if not rows:continue
            freshest=sum(1 for x in rows if str(x.get("age") or "").lower().startswith(("1 ","2 ","3 ","4 ","5 ","6 ","7 ","8 ","9 ","hour","minute")))
            score=min(100.0,len(rows)*8.0+freshest*3.0)
            top=rows[0]
            out.append(Signal(
                source=self.key,signal_type="news_momentum",topic=topic,
                summary=f"{len(rows)} świeżych wyników newsowych z ostatnich 7 dni.",
                source_url=str(top.get("url") or ""),region=region,score=score,
                confidence=min(0.9,0.4+0.05*len(rows)),observed_at=datetime.utcnow(),
                raw={"results":[{"title":x.get("title"),"url":x.get("url"),"age":x.get("age"),"description":x.get("description")} for x in rows[:5]]}
            ))
        return sorted(out,key=lambda x:x.score or 0,reverse=True)[:limit]
