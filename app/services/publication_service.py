from __future__ import annotations
import json
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PipelineStatus, Post, Profile, PublicationAttempt
from . import publisher

RETRY_DELAYS_MINUTES=(1,5,15)

def _platforms(post:Post)->list[str]:
    try:
        rows=json.loads(post.platforms or "[]")
    except Exception:
        rows=[]
    return [str(x).strip().lower() for x in rows if str(x).strip()]

def _attempt(db:Session,post:Post,platform:str)->PublicationAttempt:
    row=db.scalar(select(PublicationAttempt).where(
        PublicationAttempt.post_id==post.id,
        PublicationAttempt.platform==platform
    ))
    if not row:
        row=PublicationAttempt(post_id=post.id,profile_id=post.profile_id,platform=platform,status="PENDING")
        db.add(row);db.flush()
    return row

def _load_json(value:str,default):
    try:return json.loads(value or "")
    except Exception:return default

def publish_post(db:Session,post:Post)->dict:
    from . import distribution_service
    if distribution_service.facebook(post):
        row = distribution_service.get(db, post)
        return distribution_service.operate(db, post,
            "PUBLISH_NOW" if row and row.state == "REMOTE_SCHEDULED" else "PUBLISH")
    if "facebook" in _platforms(post):
        raise ValueError("Facebook requires its own reviewed destination post")
    platforms=_platforms(post)
    if not platforms:
        raise RuntimeError("Post nie ma platform publikacji")
    asset_paths=[link.asset.path for link in sorted(post.asset_links,key=lambda x:x.position)]
    post.status=PipelineStatus.PUBLISHING.value
    db.add(post);db.commit()
    results=[];deferred=[];unknown=[]
    for platform in platforms:
        row=_attempt(db,post,platform)
        if row.status=="SUCCEEDED":
            results.append(_load_json(row.result_json,{"platform":platform}))
            continue
        if row.status=="UNKNOWN":
            unknown.append({"attempt_id":row.id,"platform":platform,"error":row.error})
            continue
        now=datetime.utcnow()
        if row.not_before and row.not_before>now:
            deferred.append({"attempt_id":row.id,"platform":platform,"not_before":row.not_before.isoformat()})
            continue

        urls=_load_json(row.staged_urls_json,[])
        if not urls and asset_paths:
            row.status="STAGING"
            row.attempts+=1
            row.started_at=now
            row.error=""
            db.add(row);db.commit()
            try:
                urls=publisher.prepare_media_urls(post.profile_id,platform,asset_paths)
                row.staged_urls_json=json.dumps(urls,ensure_ascii=False)
                row.status="STAGED"
                row.not_before=None
                db.add(row);db.commit()
            except Exception as exc:
                db.rollback()
                row=db.get(PublicationAttempt,row.id)
                row.error=str(exc)[:4000]
                if row.attempts>=len(RETRY_DELAYS_MINUTES):
                    row.status="FAILED"
                    row.finished_at=datetime.utcnow()
                    post.status=PipelineStatus.ERROR.value
                else:
                    row.status="STAGING_RETRY"
                    row.not_before=datetime.utcnow()+timedelta(minutes=RETRY_DELAYS_MINUTES[row.attempts-1])
                    post.status=PipelineStatus.SCHEDULED.value
                    deferred.append({"attempt_id":row.id,"platform":platform,"not_before":row.not_before.isoformat(),"error":row.error})
                db.add(row);db.add(post);db.commit()
                if row.status=="FAILED":
                    return {"post_id":post.id,"status":post.status,"results":results,"deferred":deferred,
                            "errors":[{"attempt_id":row.id,"platform":platform,"error":row.error}]}
                continue

        row.status="REMOTE_CALL_STARTED"
        row.started_at=datetime.utcnow()
        row.error=""
        db.add(row);db.commit()
        try:
            result=publisher.publish_prepared(
                post.profile_id,platform,post.format,post.caption,asset_paths,urls,post.title
            )
            row.status="SUCCEEDED"
            row.result_json=json.dumps(result,ensure_ascii=False)
            row.error=""
            row.finished_at=datetime.utcnow()
            db.add(row);db.commit()
            results.append(result)
        except Exception as exc:
            # Once the platform request started, a network/API exception can be ambiguous:
            # the remote service may have accepted the post before the response was lost.
            db.rollback()
            row=db.get(PublicationAttempt,row.id)
            row.status="UNKNOWN"
            row.error=str(exc)[:4000]
            row.finished_at=datetime.utcnow()
            post=db.get(Post,post.id)
            post.status=PipelineStatus.PUBLISH_UNKNOWN.value
            db.add(row);db.add(post);db.commit()
            unknown.append({"attempt_id":row.id,"platform":platform,"error":row.error})
            break

    db.refresh(post)
    if unknown:
        post.status=PipelineStatus.PUBLISH_UNKNOWN.value
        db.add(post);db.commit()
        return {"post_id":post.id,"status":post.status,"results":results,"unknown":unknown,"deferred":deferred}

    attempts=db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id==post.id)).all()
    if attempts and all(x.status=="SUCCEEDED" for x in attempts) and len(attempts)>=len(platforms):
        post.status=PipelineStatus.PUBLISHED.value
        post.published_at=datetime.utcnow()
        post.external_id=json.dumps(results,ensure_ascii=False)[:4000]
        db.add(post);db.commit()
        return {"post_id":post.id,"status":post.status,"results":results,"deferred":[]}

    if deferred:
        post.status=PipelineStatus.SCHEDULED.value
        db.add(post);db.commit()
    return {"post_id":post.id,"status":post.status,"results":results,"deferred":deferred}

def unknown_attempts(db:Session,profile_id:str|None=None,workspace_id:str|None=None)->list[dict]:
    stmt=select(PublicationAttempt)
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==PublicationAttempt.profile_id).where(Profile.workspace_id==workspace_id)
    stmt=stmt.where(PublicationAttempt.status=="UNKNOWN").order_by(PublicationAttempt.updated_at.desc())
    if profile_id:
        stmt=stmt.where(PublicationAttempt.profile_id==profile_id)
    rows=db.scalars(stmt).all()
    return [{
        "id":x.id,"post_id":x.post_id,"profile_id":x.profile_id,"platform":x.platform,
        "status":x.status,"error":x.error,"started_at":x.started_at,"finished_at":x.finished_at,
        "staged_urls":_load_json(x.staged_urls_json,[])
    } for x in rows]

def resolve_unknown(db:Session,attempt_id:int,action:str,external_id:str="")->dict:
    row=db.get(PublicationAttempt,attempt_id)
    if not row or row.status!="UNKNOWN":
        raise RuntimeError("Publication attempt is not UNKNOWN")
    post=db.get(Post,row.post_id)
    action=action.strip().lower()
    if row.platform == "facebook":
        raise ValueError("Facebook ambiguity requires distribution reconciliation; blind retries are disabled")
    if action=="retry":
        row.status="STAGED" if _load_json(row.staged_urls_json,[]) else "PENDING"
        row.error=""
        row.not_before=None
        row.finished_at=None
        if post:
            post.status=PipelineStatus.SCHEDULED.value
            db.add(post)
    elif action=="mark_published":
        row.status="SUCCEEDED"
        row.error=""
        row.result_json=json.dumps({
            "platform":row.platform,
            "manual_reconciliation":True,
            "external_id":external_id or None
        },ensure_ascii=False)
        row.finished_at=datetime.utcnow()
        if post:
            siblings=db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id==post.id)).all()
            if all(x.id==row.id or x.status=="SUCCEEDED" for x in siblings):
                post.status=PipelineStatus.PUBLISHED.value
                post.published_at=post.published_at or datetime.utcnow()
                db.add(post)
    else:
        raise ValueError("action must be retry or mark_published")
    db.add(row);db.commit()
    return {"attempt_id":row.id,"post_id":row.post_id,"platform":row.platform,"status":row.status,
            "post_status":post.status if post else None}


def recover_interrupted(db:Session)->dict:
    from . import distribution_service
    distribution_service.recover_interrupted(db)
    posts=db.scalars(select(Post).where(Post.status==PipelineStatus.PUBLISHING.value)).all()
    recovered=[];unknown=[]
    for post in posts:
        attempts=db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id==post.id)).all()
        if attempts and all(x.status=="SUCCEEDED" for x in attempts):
            post.status=PipelineStatus.PUBLISHED.value
            post.published_at=post.published_at or datetime.utcnow()
            db.add(post);db.commit()
            recovered.append({"post_id":post.id,"status":"PUBLISHED"})
            continue
        ambiguous=[x for x in attempts if x.status in {"REMOTE_CALL_STARTED","UNKNOWN"}]
        if ambiguous:
            for row in ambiguous:
                row.status="UNKNOWN"
                if not row.error:
                    row.error="Application restarted after remote publish request started; remote state requires reconciliation."
                row.finished_at=row.finished_at or datetime.utcnow()
                db.add(row)
            post.status=PipelineStatus.PUBLISH_UNKNOWN.value
            db.add(post);db.commit()
            unknown.append({"post_id":post.id,"attempt_ids":[x.id for x in ambiguous]})
            continue
        # PENDING/STAGING/STAGED never crossed the social-platform request boundary.
        for row in attempts:
            if row.status=="STAGING":
                row.status="STAGING_RETRY"
                row.not_before=datetime.utcnow()
                db.add(row)
        post.status=PipelineStatus.SCHEDULED.value
        db.add(post);db.commit()
        recovered.append({"post_id":post.id,"status":"SCHEDULED"})
    return {"recovered":recovered,"unknown":unknown}
