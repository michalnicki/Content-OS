from __future__ import annotations
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EditorialSlot, Post, PerformanceSnapshot
from .time_utils import local_now
from . import distribution_service

def month_bounds(month:str|None=None):
    if month:
        start=datetime.strptime(month[:10],"%Y-%m-%d").replace(hour=0,minute=0,second=0,microsecond=0)
        start=start.replace(day=1)
    else:
        now=local_now();start=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    if start.month==12:next_month=start.replace(year=start.year+1,month=1)
    else:next_month=start.replace(month=start.month+1)
    grid_start=start-timedelta(days=start.weekday())
    grid_end=next_month+timedelta(days=(7-next_month.weekday())%7)
    if (grid_end-grid_start).days<35:grid_end+=timedelta(days=7)
    return start,next_month,grid_start,grid_end

def build_calendar(db:Session,profile_id:str,month:str|None=None)->dict:
    month_start,next_month,grid_start,grid_end=month_bounds(month)
    slots=db.scalars(select(EditorialSlot).where(
        EditorialSlot.profile_id==profile_id,
        EditorialSlot.scheduled_for>=grid_start,
        EditorialSlot.scheduled_for<grid_end
    ).order_by(EditorialSlot.scheduled_for)).all()
    slots=[x for x in slots if not x.post_id] # linked posts own schedule/status
    slot_post_ids=set()
    posts=db.scalars(select(Post).where(
        Post.profile_id==profile_id,
        Post.review_state != "ARCHIVED",
        Post.publish_at.is_not(None),
        Post.publish_at>=grid_start,
        Post.publish_at<grid_end
    ).order_by(Post.publish_at)).all()
    items=[]
    for x in slots:
        items.append({
            "kind":"slot","id":x.id,"post_id":x.post_id,"at":x.scheduled_for,
            "theme":x.theme,"format":x.format,"content_tier":x.content_tier,"platform":x.platform,
            "status":x.status,"objective":x.objective,"lane":x.lane
        })
    for p in posts:
        if p.id in slot_post_ids:continue
        items.append({
            "kind":"post","id":p.id,"post_id":p.id,"at":p.publish_at,
            "theme":p.title or p.category or "Post","format":p.format,"content_tier":p.content_tier,
            "platform":"facebook" if '"facebook"' in (p.platforms or "") else "instagram",
            "status":p.status,"objective":"","lane":"manual",
            "meta_scheduled":any(x.state == "REMOTE_SCHEDULED" for x in p.distributions),
            "distributions":[distribution_service.serialize(x) for x in p.distributions],
        })
    # Imported history appears in the same calendar without turning remote
    # Facebook posts into Content OS publication jobs.
    imported=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile_id,
        PerformanceSnapshot.platform=="facebook",
        PerformanceSnapshot.published_at>=grid_start,
        PerformanceSnapshot.published_at<grid_end,
    ).order_by(PerformanceSnapshot.published_at,PerformanceSnapshot.captured_at.desc())).all()
    seen_external=set()
    existing_external=" ".join(p.external_id or "" for p in posts)
    for snap in imported:
        if snap.external_content_id in seen_external or snap.external_content_id in existing_external:
            continue
        seen_external.add(snap.external_content_id)
        items.append({
            "kind":"facebook_history","id":snap.id,"post_id":None,"at":snap.published_at,
            "theme":snap.theme or "Post Facebook","format":snap.format or "post",
            "content_tier":"STANDARD","platform":"facebook","status":"PUBLISHED",
            "objective":"","lane":"imported",
        })
    items.sort(key=lambda x:x["at"])
    return {
        "profile_id":profile_id,
        "month":month_start.date().isoformat(),
        "grid_start":grid_start.date().isoformat(),
        "grid_end":grid_end.date().isoformat(),
        "items":items,
    }


def reschedule_slot(db:Session,slot_id:int,scheduled_for:datetime)->dict:
    slot=db.get(EditorialSlot,slot_id)
    if not slot:
        raise RuntimeError("Editorial slot not found")
    if slot.post_id:
        from . import distribution_service
        post = db.get(Post, slot.post_id)
        if post and distribution_service.facebook(post):
            return distribution_service.schedule(db, post, scheduled_for)
    slot.scheduled_for=scheduled_for
    db.add(slot)
    if slot.post_id:
        post=db.get(Post,slot.post_id)
        if post:
            post.publish_at=scheduled_for
            db.add(post)
    db.commit()
    db.refresh(slot)
    return {"id":slot.id,"scheduled_for":slot.scheduled_for,"post_id":slot.post_id}
