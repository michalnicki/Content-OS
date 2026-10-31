from __future__ import annotations
from datetime import datetime
import httpx
from .base import Signal

class GdeltNewsProvider:
    key="gdelt_news"
    def available(self)->bool:
        return True

    def _timeline(self,topic:str)->tuple[float,dict]:
        r=httpx.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query":f'"{topic}"',
                "mode":"timelinevolraw",
                "format":"json",
                "timespan":"14d",
            },
            timeout=25,
        )
        r.raise_for_status()
        data=r.json()
        series=[]
        for block in data.get("timeline") or data.get("Timeline") or []:
            if isinstance(block,dict):
                series.extend(block.get("data") or [])
        values=[]
        for item in series:
            if not isinstance(item,dict):continue
            raw=item.get("value")
            try: values.append(float(raw))
            except Exception: continue
        if not values:
            return 0.0,data
        split=max(1,len(values)//2)
        early=sum(values[:split])/max(1,len(values[:split]))
        late=sum(values[split:])/max(1,len(values[split:]))
        momentum=((late+1.0)/(early+1.0)-1.0)*100.0
        return max(-100.0,min(300.0,momentum)),data

    def _articles(self,topic:str,limit:int=5)->list[dict]:
        r=httpx.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query":f'"{topic}"',
                "mode":"artlist",
                "format":"json",
                "timespan":"7d",
                "maxrecords":str(max(1,min(limit,20))),
                "sort":"hybridrel",
            },
            timeout=25,
        )
        r.raise_for_status()
        data=r.json()
        rows=data.get("articles") or data.get("Articles") or []
        out=[]
        for x in rows[:limit]:
            if not isinstance(x,dict):continue
            out.append({
                "title":x.get("title"),
                "url":x.get("url"),
                "domain":x.get("domain"),
                "language":x.get("language"),
                "seendate":x.get("seendate"),
            })
        return out

    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        signals=[]
        per_topic=max(1,min(5,limit))
        for topic in topics[:per_topic]:
            topic=(topic or "").strip()
            if len(topic)<3:continue
            try:
                momentum,raw=self._timeline(topic)
                articles=self._articles(topic,5)
                confidence=min(0.9,0.45+0.08*len(articles))
                top_url=articles[0].get("url","") if articles else ""
                score=max(0.0,50.0+momentum)
                signals.append(Signal(
                    source=self.key,
                    signal_type="news_momentum",
                    topic=topic,
                    summary=f"GDELT: zmiana wolumenu newsowego ~{momentum:+.1f}% między połowami ostatnich 14 dni; {len(articles)} przykładowych artykułów.",
                    source_url=top_url or "https://www.gdeltproject.org/",
                    region=region,
                    score=round(score,2),
                    confidence=confidence,
                    observed_at=datetime.utcnow(),
                    raw={"momentum_percent":round(momentum,2),"articles":articles},
                ))
            except Exception:
                continue
        return sorted(signals,key=lambda s:s.score or 0,reverse=True)[:limit]
