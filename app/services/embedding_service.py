from __future__ import annotations
import json
import math
import os
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, AssetEmbedding

def _cfg()->dict:
    return {
        "base_url":os.getenv("CONTENT_OS_EMBEDDING_BASE_URL",os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1")).rstrip("/"),
        "model":os.getenv("CONTENT_OS_EMBEDDING_MODEL","").strip(),
    }

def available()->bool:
    return bool(_cfg()["model"])

def embed_texts(texts:list[str])->list[list[float]]:
    cfg=_cfg()
    if not cfg["model"]:
        raise RuntimeError("Ustaw CONTENT_OS_EMBEDDING_MODEL")
    r=httpx.post(
        cfg["base_url"]+"/embeddings",
        json={"model":cfg["model"],"input":texts},
        timeout=120,
    )
    r.raise_for_status()
    data=r.json().get("data") or []
    ordered=sorted(data,key=lambda x:int(x.get("index",0)))
    vectors=[x.get("embedding") for x in ordered]
    if len(vectors)!=len(texts) or any(not isinstance(v,list) for v in vectors):
        raise RuntimeError("Embedding API zwróciło niepoprawne dane")
    return [[float(x) for x in v] for v in vectors]

def asset_text(asset:Asset)->str:
    try:
        data=json.loads(asset.tags or "{}")
    except Exception:
        data={}
    vision=data.get("vision") if isinstance(data,dict) and isinstance(data.get("vision"),dict) else {}
    subject=str(vision.get("subject") or "")
    tags=" ".join(str(x) for x in (vision.get("tags") or []))
    issues=" ".join(str(x) for x in (vision.get("issues") or []))
    return " | ".join(x for x in [subject,tags,issues] if x).strip()

def index_assets(db:Session,profile_id:str,limit:int=64,force:bool=False)->dict:
    cfg=_cfg()
    if not cfg["model"]:
        return {"profile_id":profile_id,"indexed":0,"skipped":0,"available":False}
    assets=db.scalars(select(Asset).where(
        Asset.profile_id==profile_id,
        Asset.media_type.in_(["image","video"]),
        Asset.ai_score.is_not(None)
    ).order_by(Asset.id).limit(5000)).all()
    pending=[];skipped=0
    for asset in assets:
        text=asset_text(asset)
        if not text:
            skipped+=1;continue
        existing=db.scalar(select(AssetEmbedding).where(
            AssetEmbedding.asset_id==asset.id,
            AssetEmbedding.model==cfg["model"]
        ))
        if existing and not force and existing.source_text==text:
            skipped+=1;continue
        pending.append((asset,text,existing))
        if len(pending)>=limit:break
    if not pending:
        return {"profile_id":profile_id,"indexed":0,"skipped":skipped,"available":True,"model":cfg["model"]}
    vectors=embed_texts([x[1] for x in pending])
    for (asset,text,existing),vector in zip(pending,vectors):
        row=existing or AssetEmbedding(asset_id=asset.id,profile_id=profile_id,model=cfg["model"],vector_json="[]",dimensions=len(vector))
        row.source_text=text
        row.vector_json=json.dumps(vector,separators=(",",":"))
        row.dimensions=len(vector)
        db.add(row)
    db.commit()
    return {"profile_id":profile_id,"indexed":len(pending),"skipped":skipped,"available":True,"model":cfg["model"]}

def _cosine(a:list[float],b:list[float])->float:
    if not a or not b or len(a)!=len(b):return 0.0
    dot=sum(x*y for x,y in zip(a,b))
    na=math.sqrt(sum(x*x for x in a));nb=math.sqrt(sum(y*y for y in b))
    if na==0 or nb==0:return 0.0
    return dot/(na*nb)

def semantic_scores(db:Session,profile_id:str,query:str,asset_ids:list[int]|None=None)->dict[int,float]:
    cfg=_cfg()
    if not cfg["model"] or not query.strip():
        return {}
    q=embed_texts([query.strip()])[0]
    stmt=select(AssetEmbedding).where(
        AssetEmbedding.profile_id==profile_id,
        AssetEmbedding.model==cfg["model"]
    )
    if asset_ids:
        stmt=stmt.where(AssetEmbedding.asset_id.in_(asset_ids))
    rows=db.scalars(stmt).all()
    out={}
    for row in rows:
        try:v=json.loads(row.vector_json)
        except Exception:continue
        score=(_cosine(q,[float(x) for x in v])+1.0)/2.0
        out[row.asset_id]=round(max(0.0,min(1.0,score)),6)
    return out
