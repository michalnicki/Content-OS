from __future__ import annotations
import json
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import PerformanceSnapshot
from . import meta_api

SAFE_MEDIA_METRICS = "views,reach,total_interactions,saved,shares"

def _metric_value(item: dict):
    if "total_value" in item and isinstance(item.get("total_value"), dict):
        return item["total_value"].get("value")
    values=item.get("values") or []
    if values and isinstance(values[0], dict):
        return values[0].get("value")
    return None

def _insights(media_id: str, profile_id: str) -> dict:
    data=meta_api._request("GET",f"{media_id}/insights",profile_id=profile_id,
                           params={"metric":SAFE_MEDIA_METRICS}).get("data",[])
    out={}
    for item in data:
        value=_metric_value(item)
        if isinstance(value,(int,float)):
            out[str(item.get("name"))]=int(value)
    return out

def ingest_instagram_performance(db: Session, profile_id: str, limit: int=50) -> dict:
    ig=meta_api._ig_id(profile_id)
    media=meta_api._request("GET",f"{ig}/media",profile_id=profile_id,params={
        "fields":"id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink",
        "limit":str(max(1,min(limit,100)))
    }).get("data",[])
    created=0;errors=[]
    captured=datetime.utcnow()
    for item in media:
        mid=str(item.get("id") or "")
        if not mid: continue
        try:
            insights={}
            try:
                insights=_insights(mid,profile_id)
            except Exception as exc:
                # Basic counts are still useful if the token lacks manage_insights
                errors.append({"media_id":mid,"stage":"insights","error":str(exc)})
            ts=item.get("timestamp")
            published=None
            if ts:
                try: published=datetime.fromisoformat(str(ts).replace("Z","+00:00")).replace(tzinfo=None)
                except Exception: pass
            caption=str(item.get("caption") or "")
            theme=(caption.split("\n",1)[0][:120] if caption else str(item.get("media_product_type") or item.get("media_type") or "post").lower())
            row=PerformanceSnapshot(
                profile_id=profile_id,platform="instagram",external_content_id=mid,
                theme=theme,format=str(item.get("media_product_type") or item.get("media_type") or "").lower(),
                published_at=published,captured_at=captured,
                views=insights.get("views"),reach=insights.get("reach"),
                likes=int(item.get("like_count") or 0),comments=int(item.get("comments_count") or 0),
                shares=insights.get("shares"),saves=insights.get("saved"),
                raw_json=json.dumps({"media":item,"insights":insights},ensure_ascii=False)
            )
            db.add(row);db.commit();created+=1
        except Exception as exc:
            db.rollback();errors.append({"media_id":mid,"stage":"persist","error":str(exc)})
    return {"profile_id":profile_id,"platform":"instagram","created":created,"errors":errors}
