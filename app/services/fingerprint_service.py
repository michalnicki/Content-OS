from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from ..models import Asset, AssetFingerprint
from . import ai_quality, video_intelligence

def dhash64(path:Path)->str:
    with Image.open(path) as original:
        img=ImageOps.exif_transpose(original).convert("L").resize((9,8),Image.Resampling.LANCZOS)
        pixels=list(img.getdata())
    value=0
    bit=0
    for y in range(8):
        row=y*9
        for x in range(8):
            if pixels[row+x] > pixels[row+x+1]:
                value |= (1 << bit)
            bit += 1
    return f"{value:016x}"

def ensure(db:Session,asset:Asset,force:bool=False)->AssetFingerprint|None:
    if asset.media_type not in {"image","video"}:
        return None
    row=db.get(AssetFingerprint,asset.id)
    if row and not force:
        return row
    path=video_intelligence.poster_for(asset) if asset.media_type=="video" else ai_quality.resolve_image(asset)
    h=dhash64(path)
    if not row:
        row=AssetFingerprint(asset_id=asset.id,profile_id=asset.profile_id,algorithm="dhash64",hash_hex=h)
    else:
        row.hash_hex=h
    db.add(row);db.commit();db.refresh(row)
    return row

def distance_hex(a:str,b:str)->int:
    try:return (int(a,16)^int(b,16)).bit_count()
    except Exception:return 64

def similarity(a:str,b:str)->float:
    return max(0.0,1.0-distance_hex(a,b)/64.0)
