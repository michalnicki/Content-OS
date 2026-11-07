from __future__ import annotations
import json
import os
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import PipelineStatus, Post, PostAsset, Profile, ProfilePolicy, PublicationAttempt
from . import publication_service
from .time_utils import local_now

def enabled()->bool:
    return os.getenv("CONTENT_OS_AUTOPUBLISH_ENABLED","").strip().lower() in {"1","true","yes"}

def run_due_once(db:Session,limit:int=10,workspace_id:str|None=None)->dict:
    stmt=select(Post).join(ProfilePolicy,ProfilePolicy.profile_id==Post.profile_id)
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==Post.profile_id).where(Profile.workspace_id==workspace_id)
    stmt=stmt.where(
        ProfilePolicy.publishing_enabled.is_(True),
        Post.status==PipelineStatus.SCHEDULED.value,
        Post.publish_at.is_not(None),
    ).options(selectinload(Post.asset_links).selectinload(PostAsset.asset)).order_by(
        Post.publish_at.asc()
    ).limit(max(limit*5,25))
    candidates=db.scalars(stmt).unique().all()
    posts=[]
    for post in candidates:
        from . import distribution_service
        if distribution_service.facebook(post):
            row = distribution_service.get(db, post)
            if row and row.remote_id and row.state == "REMOTE_SCHEDULED":
                distribution_service.reconcile(db, post)
            # Facebook owns approved schedules; never turn a local due date
            # (including old data) into a second provider write.
            continue
        # Meta-native scheduled posts are managed by Facebook, not by
        # Content OS's local due-job scheduler.
        remote=db.scalar(select(PublicationAttempt.id).where(
            PublicationAttempt.post_id==post.id,
            PublicationAttempt.platform=="facebook",
            PublicationAttempt.status.in_(["REMOTE_SCHEDULED","REMOTE_CALL_STARTED","UNKNOWN","SUCCEEDED"]),
        ))
        if remote:
            continue
        policy=db.get(ProfilePolicy,post.profile_id)
        now=local_now((policy.audience_timezone or policy.timezone) if policy else None)
        if post.publish_at<=now:
            posts.append(post)
        if len(posts)>=limit:
            break
    published=[];deferred=[];unknown=[];errors=[]
    for post in posts:
        try:
            result=publication_service.publish_post(db,post)
            status=result.get("status")
            if status==PipelineStatus.PUBLISHED.value:
                published.append(result)
            elif status==PipelineStatus.PUBLISH_UNKNOWN.value:
                unknown.append(result)
            elif result.get("deferred"):
                deferred.append(result)
        except Exception as exc:
            db.rollback()
            current=db.get(Post,post.id)
            if current and current.status==PipelineStatus.PUBLISHING.value:
                current.status=PipelineStatus.ERROR.value
                db.add(current);db.commit()
            errors.append({"post_id":post.id,"error":str(exc)})
    return {
        "checked":len(posts),"published":published,"deferred":deferred,
        "unknown":unknown,"errors":errors
    }
