from __future__ import annotations
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EditorialSlot, Post
from .time_utils import local_now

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
    slot_post_ids={x.post_id for x in slots if x.post_id}
    posts=db.scalars(select(Post).where(
        Post.profile_id==profile_id,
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
            "platform":"instagram","status":p.status,"objective":"","lane":"legacy"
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
