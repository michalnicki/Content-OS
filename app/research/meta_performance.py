from __future__ import annotations
from datetime import datetime
from .base import Signal
from ..services import meta_api

class MetaPerformanceProvider:
    key="meta_performance"
    def available(self)->bool:
        try:
            s=meta_api.status(test=False)
            return bool(s.configured)
        except Exception:
            return False

    def collect(self,topics:list[str],region:str="PL",limit:int=20,profile_id:str|None=None):
        if not profile_id:
            raise RuntimeError("MetaPerformanceProvider wymaga profile_id")
        signals=[]
        try:
            ig=meta_api._ig_id(profile_id)
            media=meta_api._request("GET",f"{ig}/media",profile_id=profile_id,params={
                "fields":"id,caption,media_type,timestamp,like_count,comments_count",
                "limit":str(max(12,min(limit*2,50)))
            }).get("data",[])
            for item in media:
                caption=str(item.get("caption") or "").strip()
                topic=(caption.split("\n",1)[0][:160] if caption else f"instagram:{item.get('media_type','post').lower()}")
                engagement=(int(item.get("like_count") or 0)+2*int(item.get("comments_count") or 0))
                signals.append(Signal(
                    source=self.key,signal_type="historical_performance",topic=topic,
                    summary=f"IG {item.get('media_type','POST')}: likes {item.get('like_count',0)}, komentarze {item.get('comments_count',0)}.",
                    source_url="",region=region,score=float(engagement),confidence=0.55,
                    observed_at=datetime.utcnow(),
                    raw={"platform":"instagram","external_id":item.get("id"),"media_type":item.get("media_type"),
                         "timestamp":item.get("timestamp"),"like_count":item.get("like_count"),
                         "comments_count":item.get("comments_count"),"caption":caption}
                ))
        except Exception:
            pass
        try:
            page=meta_api.cfg(profile_id).get("page_id")
            if page:
                posts=meta_api._request("GET",f"{page}/posts",profile_id=profile_id,params={
                    "fields":"id,message,created_time,shares,comments.limit(0).summary(true),reactions.limit(0).summary(true)",
                    "limit":str(max(12,min(limit*2,50)))
                }).get("data",[])
                for item in posts:
                    comments=((item.get("comments") or {}).get("summary") or {}).get("total_count",0)
                    reactions=((item.get("reactions") or {}).get("summary") or {}).get("total_count",0)
                    shares=(item.get("shares") or {}).get("count",0)
                    score=float(reactions+2*comments+3*shares)
                    msg=str(item.get("message") or "").strip()
                    signals.append(Signal(
                        source=self.key,signal_type="historical_performance",
                        topic=(msg.split("\n",1)[0][:160] if msg else "facebook:post"),
                        summary=f"FB: reakcje {reactions}, komentarze {comments}, udostępnienia {shares}.",
                        region=region,score=score,confidence=0.6,observed_at=datetime.utcnow(),
                        raw={"platform":"facebook","external_id":item.get("id"),"created_time":item.get("created_time"),
                             "reactions":reactions,"comments":comments,"shares":shares,"message":msg}
                    ))
        except Exception:
            pass
        return sorted(signals,key=lambda s:s.score or 0,reverse=True)[:limit]
