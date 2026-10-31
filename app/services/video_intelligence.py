from __future__ import annotations
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

from . import ai_quality, google_drive_api

ROOT=Path(__file__).resolve().parents[2]
CACHE=ROOT/"cache"/"video_posters"
CACHE.mkdir(parents=True,exist_ok=True)

def _source_meta(asset)->dict:
    try:data=json.loads(asset.tags or "{}")
    except Exception:data={}
    meta=data.get("source_meta") if isinstance(data,dict) else {}
    return meta if isinstance(meta,dict) else {}

def _probe_local(path:Path)->dict[str,Any]:
    ffprobe=os.getenv("FFPROBE_BIN","ffprobe").strip() or "ffprobe"
    try:
        proc=subprocess.run([
            ffprobe,"-v","error","-print_format","json",
            "-show_streams","-show_format",str(path)
        ],capture_output=True,text=True,timeout=30,check=True)
        data=json.loads(proc.stdout or "{}")
        video=next((x for x in data.get("streams",[]) if x.get("codec_type")=="video"),{})
        duration=video.get("duration") or (data.get("format") or {}).get("duration")
        return {
            "width":int(video.get("width") or 0) or None,
            "height":int(video.get("height") or 0) or None,
            "duration_ms":round(float(duration)*1000) if duration else None,
            "codec":video.get("codec_name"),
            "fps":video.get("avg_frame_rate"),
        }
    except Exception:
        return {}

def poster_for(asset)->Path:
    if asset.source=="google_drive" and asset.path.startswith("drive:"):
        return google_drive_api.thumbnail_file(asset.path[6:])
    src=Path(asset.path)
    if not src.is_file():
        raise FileNotFoundError(f"Brak pliku wideo: {src}")
    out=CACHE/f"{asset.id}.jpg"
    if out.exists() and out.stat().st_mtime>=src.stat().st_mtime:
        return out
    ffmpeg=os.getenv("FFMPEG_BIN","ffmpeg").strip() or "ffmpeg"
    for second in ("1","0"):
        try:
            subprocess.run([
                ffmpeg,"-hide_banner","-loglevel","error","-y",
                "-ss",second,"-i",str(src),"-frames:v","1",
                "-vf","scale='min(1280,iw)':-2",str(out)
            ],capture_output=True,text=True,timeout=60,check=True)
            if out.exists() and out.stat().st_size>0:
                return out
        except Exception:
            continue
    raise RuntimeError("Nie udało się wygenerować podglądu wideo. Sprawdź FFMPEG_BIN.")

def metadata(asset)->dict[str,Any]:
    meta=_source_meta(asset)
    if asset.source=="google_drive":
        return {
            "width":meta.get("width"),"height":meta.get("height"),
            "duration_ms":meta.get("duration_ms"),"mime_type":meta.get("mime_type")
        }
    path=Path(asset.path)
    local=_probe_local(path) if path.is_file() else {}
    return local

def assess(asset,profile_description:str="")->dict[str,Any]:
    if asset.media_type!="video":
        raise ValueError("Video intelligence wymaga assetu video")
    poster=poster_for(asset)
    meta=metadata(asset)
    technical=ai_quality.technical_quality(
        poster,source_width=meta.get("width"),source_height=meta.get("height")
    )
    vision=ai_quality.vision_quality(
        poster,
        profile_description+" Representative frame from a video/Reel. Judge visual suitability, not motion you cannot see."
    )
    overall=round(
        technical["technical_score"]*0.15
        + vision["composition_score"]*0.20
        + vision["aesthetic_score"]*0.20
        + vision["publishability_score"]*0.45,
        1
    )
    return {
        "asset_id":asset.id,"technical":technical,"vision":vision,
        "video_meta":meta,"overall_score":overall,
        "analysis_source":"drive_video_thumbnail" if asset.source=="google_drive" else "local_video_poster",
        "limitations":["motion/audio quality is not assessed by poster-frame QA yet"],
    }
