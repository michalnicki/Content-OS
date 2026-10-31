from __future__ import annotations
import json
import os
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import PipelineStatus, Post, PostAsset, ProfilePolicy
from .publisher import publish_to_platform
from .time_utils import local_now

def enabled()->bool:
    return os.getenv("CONTENT_OS_AUTOPUBLISH_ENABLED","").strip().lower() in {"1","true","yes"}

def run_due_once(db:Session,limit:int=10)->dict:
    candidates=db.scalars(
        select(Post).join(ProfilePolicy,ProfilePolicy.profile_id==Post.profile_id).where(
            ProfilePolicy.publishing_enabled.is_(True),
            Post.status==PipelineStatus.SCHEDULED.value,
            Post.publish_at.is_not(None),
        ).options(selectinload(Post.asset_links).selectinload(PostAsset.asset))
        .order_by(Post.publish_at.asc())
        .limit(max(limit*5,25))
    ).unique().all()
    posts=[]
    for post in candidates:
        policy=db.get(ProfilePolicy,post.profile_id)
        now=local_now(policy.timezone if policy else None)
        if post.publish_at<=now:
            posts.append(post)
        if len(posts)>=limit:
            break
    published=[];errors=[]
    for post in posts:
        post.status=PipelineStatus.PUBLISHING.value
        db.commit()
        try:
            try:
                platforms=json.loads(post.platforms or "[]")
            except Exception:
                platforms=[]
            asset_paths=[link.asset.path for link in sorted(post.asset_links,key=lambda x:x.position)]
            results=[]
            for platform in platforms:
                results.append(publish_to_platform(
                    post.profile_id,platform,post.format,post.caption,asset_paths,post.title
                ))
            post.status=PipelineStatus.PUBLISHED.value
            policy=db.get(ProfilePolicy,post.profile_id)
            post.published_at=local_now(policy.timezone if policy else None)
            post.external_id=json.dumps(results,ensure_ascii=False)[:4000]
            db.commit()
            published.append({"post_id":post.id,"results":results})
        except Exception as exc:
            db.rollback()
            current=db.get(Post,post.id)
            if current:
                current.status=PipelineStatus.ERROR.value
                db.commit()
            errors.append({"post_id":post.id,"error":str(exc)})
    return {"checked":len(posts),"published":published,"errors":errors}
