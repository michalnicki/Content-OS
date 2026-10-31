from __future__ import annotations
import os
from datetime import datetime
import httpx
from .base import Signal

class SerpApiTrendsProvider:
    key="serpapi_trends"
    def available(self)->bool:
        return bool(os.getenv("SERPAPI_API_KEY","").strip())
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        api_key=os.getenv("SERPAPI_API_KEY","").strip()
        if not api_key:raise RuntimeError("Brak SERPAPI_API_KEY")
        out=[]
        cleaned=[x.strip()[:100] for x in topics if x.strip()][:20]
        for start in range(0,len(cleaned),5):
            batch=cleaned[start:start+5]
            r=httpx.get("https://serpapi.com/search.json",params={
                "engine":"google_trends","q":",".join(batch),"geo":region.upper(),
                "data_type":"TIMESERIES","date":"today 3-m","api_key":api_key
            },timeout=45)
            r.raise_for_status()
            payload=r.json()
            timeline=((payload.get("interest_over_time") or {}).get("timeline_data") or [])
            series={q:[] for q in batch}
            for point in timeline:
                for value in point.get("values") or []:
                    q=str(value.get("query") or "")
                    if q in series:
                        try:series[q].append(float(value.get("extracted_value")))
                        except Exception:pass
            for q,vals in series.items():
                if not vals:continue
                recent=vals[-1]
                baseline=sum(vals[:-1])/max(1,len(vals)-1) if len(vals)>1 else recent
                momentum=(recent-baseline)/max(1.0,baseline)
                score=max(0.0,min(100.0,recent+max(-25.0,min(25.0,momentum*25.0))))
                out.append(Signal(
                    source=self.key,signal_type="search_interest",topic=q,
                    summary=f"Google Trends: bieżące zainteresowanie {recent:.0f}/100; zmiana względem średniej {momentum*100:+.0f}%.",
                    source_url="https://trends.google.com/trends/",region=region,score=round(score,2),
                    confidence=0.82 if len(vals)>=8 else 0.65,observed_at=datetime.utcnow(),
                    raw={"current":recent,"baseline":round(baseline,2),"momentum":round(momentum,4),"points":len(vals)}
                ))
        return sorted(out,key=lambda x:x.score or 0,reverse=True)[:limit]
