from __future__ import annotations
import json
import os
from datetime import datetime
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, Post, PostAsset, Profile
from . import google_drive_api

def enabled()->bool:
    return (
        os.getenv("CONTENT_OS_MASTER_ARCHIVE_ENABLED","").strip().lower() in {"1","true","yes"}
        and bool(os.getenv("GOOGLE_DRIVE_MASTER_FOLDER_ID","").strip())
    )

def _tags(asset:Asset)->dict:
    try:data=json.loads(asset.tags or "{}")
    except Exception:data={}
    return data if isinstance(data,dict) else {}

def _archived(asset:Asset)->bool:
    data=_tags(asset)
    archive=data.get("archive")
    return bool(isinstance(archive,dict) and isinstance(archive.get("google_drive"),dict) and archive["google_drive"].get("id"))

def _mark(asset:Asset,result:dict):
    data=_tags(asset)
    archive=data.get("archive")
    if not isinstance(archive,dict):archive={}
    archive["google_drive"]={
        "id":result.get("id"),
        "name":result.get("name"),
        "webViewLink":result.get("webViewLink"),
        "archived_at":datetime.utcnow().isoformat(),
    }
    data["archive"]=archive
    asset.tags=json.dumps(data,ensure_ascii=False)

def archive_next(db:Session,limit:int=2,workspace_id:str|None=None)->dict:
    if not enabled():
        return {"enabled":False,"archived":[]}
    folder=os.getenv("GOOGLE_DRIVE_MASTER_FOLDER_ID","").strip()
    stmt=select(Asset,Post).join(PostAsset,PostAsset.asset_id==Asset.id).join(Post,Post.id==PostAsset.post_id)
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==Post.profile_id).where(Profile.workspace_id==workspace_id)
    rows=db.execute(
        stmt.where(
            Asset.source=="comfyui",
            Post.status.in_(["SCHEDULED","PUBLISHING","PUBLISHED","ANALYZED"])
        ).order_by(Post.created_at,PostAsset.position).limit(500)
    ).all()
    archived=[];errors=[];seen=set()
    for asset,post in rows:
        if len(archived)>=max(1,min(limit,20)):
            break
        if asset.id in seen:
            continue
        seen.add(asset.id)
        if _archived(asset):
            continue
        path=Path(asset.path)
        if not path.is_file():
            errors.append({"asset_id":asset.id,"error":"Local master file missing"})
            continue
        try:
            name=f"{asset.profile_id}_post{post.id}_{asset.filename}"
            result=google_drive_api.upload_file(str(path),folder_id=folder,name=name)
            _mark(asset,result)
            db.add(asset);db.commit()
            archived.append({"asset_id":asset.id,"post_id":post.id,"drive_id":result.get("id"),"name":result.get("name")})
        except Exception as exc:
            db.rollback()
            errors.append({"asset_id":asset.id,"post_id":post.id,"error":str(exc)})
    return {"enabled":True,"archived":archived,"errors":errors}
