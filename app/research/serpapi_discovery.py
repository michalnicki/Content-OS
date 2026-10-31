from __future__ import annotations
import math
import os
from datetime import datetime
import httpx
from .base import Signal

class SerpApiDiscoveryProvider:
    key="serpapi_discovery"

    def available(self)->bool:
        return bool(os.getenv("SERPAPI_API_KEY","").strip())

    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        api_key=os.getenv("SERPAPI_API_KEY","").strip()
        if not api_key:
            raise RuntimeError("Brak SERPAPI_API_KEY")
        max_seeds=max(1,min(8,int(os.getenv("SERPAPI_DISCOVERY_SEEDS","4") or "4")))
        out=[]
        seen=set()
        for seed in [x.strip()[:100] for x in topics if x.strip()][:max_seeds]:
            r=httpx.get("https://serpapi.com/search.json",params={
                "engine":"google_trends","q":seed,"geo":region.upper(),
                "data_type":"RELATED_QUERIES","date":"today 3-m","api_key":api_key
            },timeout=45)
            r.raise_for_status()
            related=(r.json().get("related_queries") or {})
            rising=related.get("rising") or []
            for item in rising[:8]:
                query=str(item.get("query") or "").strip()
                if not query or query.casefold() in seen:
                    continue
                seen.add(query.casefold())
                raw_growth=item.get("extracted_value")
                try:growth=max(0.0,float(raw_growth))
                except Exception:growth=0.0
                # Breakouts can be thousands of percent; logarithmic compression prevents one query dominating strategy.
                score=min(100.0,25.0+18.0*math.log10(1.0+growth))
                out.append(Signal(
                    source=self.key,signal_type="rising_query",topic=query,
                    summary=f'Rising Google Trends query powiązane z "{seed}": {item.get("value") or "wzrost"}.',
                    source_url=str(item.get("link") or "https://trends.google.com/trends/"),
                    region=region,score=round(score,2),confidence=0.82,
                    observed_at=datetime.utcnow(),
                    raw={"seed":seed,"growth":raw_growth,"value":item.get("value"),"query":query}
                ))
        out.sort(key=lambda x:x.score or 0,reverse=True)
        return out[:limit]
