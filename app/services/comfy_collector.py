from __future__ import annotations
import json
import os
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ingest import sha256_file
from ..models import Asset, EditorialSlot, PipelineJob, SlotAsset
from . import comfyui_api

def _output_root() -> Path:
    value=os.getenv("COMFYUI_OUTPUT_DIR","").strip()
    if not value:
        raise RuntimeError("Ustaw COMFYUI_OUTPUT_DIR na lokalny katalog output ComfyUI")
    root=Path(value)
    if not root.exists():
        raise RuntimeError(f"Nie istnieje COMFYUI_OUTPUT_DIR: {root}")
    return root

def collect_generated_assets(db:Session,job:PipelineJob)->dict:
    try:
        result=json.loads(job.result_json or "{}")
    except Exception:
        result={}
    queued=result.get("queued") or []
    if not queued:
        raise RuntimeError("Job nie zawiera prompt_id z ComfyUI")
    payload=json.loads(job.payload_json or "{}")
    slot_id=int(payload.get("slot_id") or 0)
    slot=db.get(EditorialSlot,slot_id)
    root=_output_root()
    registered=[];pending=[];errors=[]
    for item in queued:
        prompt_id=str(item.get("prompt_id") or "")
        if not prompt_id:
            continue
        try:
            history=comfyui_api.history(prompt_id)
            files=comfyui_api.extract_output_files(history,prompt_id)
            if not files:
                pending.append(prompt_id)
                continue
            for info in files:
                path=(root / str(info.get("subfolder") or "") / str(info["filename"])).resolve()
                try:
                    path.relative_to(root.resolve())
                except ValueError:
                    raise RuntimeError("Niebezpieczna ścieżka outputu ComfyUI")
                if not path.is_file():
                    pending.append(prompt_id)
                    continue
                digest=sha256_file(path)
                existing=db.scalar(select(Asset).where(
                    Asset.profile_id==job.profile_id,
                    Asset.content_hash==digest
                ))
                if existing:
                    registered.append(existing)
                    link=db.scalar(select(SlotAsset).where(SlotAsset.slot_id==slot_id,SlotAsset.asset_id==existing.id))
                    if not link:
                        db.add(SlotAsset(slot_id=slot_id,asset_id=existing.id,profile_id=job.profile_id,origin="comfyui",status="CANDIDATE"))
                    continue
                media_type="video" if path.suffix.lower() in {".mp4",".mov",".webm",".m4v"} else "image"
                asset=Asset(profile_id=job.profile_id,source="comfyui",path=str(path),
                            filename=path.name,media_type=media_type,content_hash=digest)
                db.add(asset);db.flush();registered.append(asset)
                db.add(SlotAsset(slot_id=slot_id,asset_id=asset.id,profile_id=job.profile_id,origin="comfyui",status="CANDIDATE"))
            db.commit()
        except Exception as exc:
            db.rollback();errors.append({"prompt_id":prompt_id,"error":str(exc)})
    if slot and registered:
        slot.status="GENERATED"
        db.commit()
    return {
        "job_id":job.id,"slot_id":slot_id,
        "registered_assets":[{"id":a.id,"filename":a.filename,"media_type":a.media_type} for a in registered],
        "pending_prompt_ids":sorted(set(pending)),
        "errors":errors,
        "ready_for_quality":bool(registered) and not errors and not pending,
    }
