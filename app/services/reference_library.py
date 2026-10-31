from __future__ import annotations
import json
import re
import unicodedata
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ReferenceItem

def _norm(value:str)->str:
    value=unicodedata.normalize("NFKD",(value or "").casefold())
    return "".join(ch for ch in value if not unicodedata.combining(ch))

def _tokens(value:str)->set[str]:
    return {x for x in re.findall(r"[a-z0-9_]+",_norm(value)) if len(x)>=3}

def _tags(row:ReferenceItem)->list[str]:
    try:
        data=json.loads(row.tags_json or "[]")
    except Exception:
        data=[]
    return [str(x) for x in data] if isinstance(data,list) else []

def search(db:Session,profile_id:str,query:str="",limit:int=12)->list[dict]:
    rows=db.scalars(select(ReferenceItem).where(
        ReferenceItem.profile_id==profile_id,
        ReferenceItem.status.in_(["DISCOVERED","SHORTLISTED","APPROVED"])
    ).order_by(ReferenceItem.discovered_at.desc()).limit(500)).all()
    q=_tokens(query)
    scored=[]
    for row in rows:
        hay=_tokens(row.reference_type+" "+row.description+" "+" ".join(_tags(row)))
        overlap=len(q&hay) if q else 0
        score=(overlap/max(1,len(q))) if q else 0.1
        if q and overlap==0:
            continue
        scored.append((score,row))
    scored.sort(key=lambda x:(x[0],x[1].discovered_at),reverse=True)
    return [{
        "id":row.id,"source_url":row.source_url,"reference_type":row.reference_type,
        "thumbnail_url":row.thumbnail_url,"description":row.description,"tags":_tags(row),
        "license_usage":row.license_usage,"status":row.status,
        "discovered_at":row.discovered_at,
        "relevance":round(score,3),
    } for score,row in scored[:max(1,min(limit,50))]]
