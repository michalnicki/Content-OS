from __future__ import annotations
import json
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import PerformanceSnapshot
from . import meta_api

SAFE_MEDIA_METRICS = ["views","reach","total_interactions","saved","shares"]

def _metric_value(item: dict):
    if "total_value" in item and isinstance(item.get("total_value"), dict):
        return item["total_value"].get("value")
    values=item.get("values") or []
    if values and isinstance(values[0], dict):
        return values[0].get("value")
    return None

def _parse_insights(data:list[dict]) -> dict:
    out={}
    for item in data:
        value=_metric_value(item)
        if isinstance(value,(int,float)):
            out[str(item.get("name"))]=int(value)
    return out

def _insights(media_id: str, profile_id: str) -> tuple[dict,list[str]]:
    errors=[]
    try:
        data=meta_api._request(
            "GET",f"{media_id}/insights",profile_id=profile_id,
            params={"metric":",".join(SAFE_MEDIA_METRICS)}
        ).get("data",[])
        return _parse_insights(data),errors
    except Exception as exc:
        errors.append(str(exc))
    out={}
    for metric in SAFE_MEDIA_METRICS:
        try:
            data=meta_api._request(
                "GET",f"{media_id}/insights",profile_id=profile_id,
                params={"metric":metric}
            ).get("data",[])
            out.update(_parse_insights(data))
        except Exception as exc:
            errors.append(f"{metric}: {exc}")
    return out,errors

def _instagram_format(item: dict) -> str:
    media_type=str(item.get("media_type") or "").upper()
    product=str(item.get("media_product_type") or "").upper()
    if media_type=="CAROUSEL_ALBUM":
        return "carousel"
    if product=="REELS":
        return "reel"
    if media_type=="VIDEO" and product!="FEED":
        return "reel"
    return "photo"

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
                insights,metric_errors=_insights(mid,profile_id)
                if metric_errors and not insights:
                    errors.append({"media_id":mid,"stage":"insights","error":" | ".join(metric_errors[:3])})
            except Exception as exc:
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
                theme=theme,format=_instagram_format(item),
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


def ingest_facebook_performance(db: Session, profile_id: str, limit: int=50) -> dict:
    page=meta_api.cfg(profile_id).get("page_id")
    if not page:
        return {"profile_id":profile_id,"platform":"facebook","created":0,"errors":[],"skipped":"no page_id"}
    profile=meta_api._request("GET",page,profile_id=profile_id,params={
        "fields":"id,name,followers_count,fan_count"
    })
    followers=int(profile.get("followers_count") or profile.get("fan_count") or 0)
    posts=meta_api._request("GET",f"{page}/posts",profile_id=profile_id,params={
        "fields":"id,message,created_time,shares,comments.limit(0).summary(true),reactions.limit(0).summary(true)",
        "limit":str(max(1,min(limit,100)))
    }).get("data",[])
    captured=datetime.utcnow();created=0;errors=[]
    for item in posts:
        pid=str(item.get("id") or "")
        if not pid:continue
        try:
            comments=int(((item.get("comments") or {}).get("summary") or {}).get("total_count") or 0)
            reactions=int(((item.get("reactions") or {}).get("summary") or {}).get("total_count") or 0)
            shares=int((item.get("shares") or {}).get("count") or 0)
            published=None
            if item.get("created_time"):
                try:published=datetime.fromisoformat(str(item["created_time"]).replace("Z","+00:00")).replace(tzinfo=None)
                except Exception:pass
            message=str(item.get("message") or "")
            theme=(message.split("\n",1)[0][:120] if message else "facebook post")
            row=PerformanceSnapshot(
                profile_id=profile_id,platform="facebook",external_content_id=pid,
                theme=theme,format="post",published_at=published,captured_at=captured,
                followers=followers,likes=reactions,comments=comments,shares=shares,
                raw_json=json.dumps({"post":item,"page":profile},ensure_ascii=False)
            )
            db.add(row);db.commit();created+=1
        except Exception as exc:
            db.rollback();errors.append({"post_id":pid,"stage":"persist","error":str(exc)})
    return {"profile_id":profile_id,"platform":"facebook","created":created,"errors":errors}
