from __future__ import annotations
from collections import Counter
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PerformanceSnapshot, Profile

def build_topics(db:Session,profile:Profile,limit:int=12)->list[str]:
    candidates=[profile.name,profile.profile_type]
    desc=(profile.description or "").replace("; ",",")
    candidates += [x.strip(" .") for x in desc.split(",") if x.strip(" .")]
    since=datetime.utcnow()-timedelta(days=180)
    rows=db.scalars(select(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id==profile.id,
        PerformanceSnapshot.captured_at>=since
    ).order_by(PerformanceSnapshot.captured_at.desc()).limit(500)).all()
    latest={}
    for row in rows:
        key=(row.platform,row.external_content_id)
        if key not in latest:
            latest[key]=row
    counts=Counter(
        str(x.theme).strip().lower()
        for x in latest.values()
        if str(x.theme or "").strip() and len(str(x.theme).strip())<=120
    )
    candidates += [theme for theme,_ in counts.most_common(8)]
    out=[]
    seen=set()
    for value in candidates:
        clean=" ".join(str(value or "").split()).strip()
        key=clean.casefold()
        if not clean or key in seen:
            continue
        seen.add(key);out.append(clean)
        if len(out)>=limit:
            break
    return out
