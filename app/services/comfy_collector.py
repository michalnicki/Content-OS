from __future__ import annotations
import json
import os
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ingest import sha256_file
from ..models import Asset, EditorialSlot, PipelineJob, SlotAsset
from . import comfyui_api, comfy_engine

def _output_root() -> Path:
    value=os.getenv("COMFYUI_OUTPUT_DIR","").strip()
    if not value:
        raise RuntimeError("Ustaw COMFYUI_OUTPUT_DIR na lokalny katalog output ComfyUI")
    root=Path(value)
    if not root.exists():
        raise RuntimeError(f"Nie istnieje COMFYUI_OUTPUT_DIR: {root}")
    return root

def _register_file(db:Session,job:PipelineJob,slot_id:int,info:dict,root:Path)->Asset:
    path=(root / str(info.get("subfolder") or "") / str(info["filename"])).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        raise RuntimeError("Niebezpieczna ścieżka outputu ComfyUI")
    if not path.is_file():
        raise FileNotFoundError(str(path))
    digest=sha256_file(path)
    asset=db.scalar(select(Asset).where(
        Asset.profile_id==job.profile_id,
        Asset.content_hash==digest
    ))
    if not asset:
        media_type="video" if path.suffix.lower() in {".mp4",".mov",".webm",".m4v"} else "image"
        asset=Asset(
            profile_id=job.profile_id,source="comfyui",path=str(path),
            filename=path.name,media_type=media_type,content_hash=digest
        )
        db.add(asset);db.flush()
    link=db.scalar(select(SlotAsset).where(
        SlotAsset.slot_id==slot_id,SlotAsset.asset_id==asset.id
    ))
    if not link:
        db.add(SlotAsset(
            slot_id=slot_id,asset_id=asset.id,profile_id=job.profile_id,
            origin="comfyui",status="CANDIDATE"
        ))
    return asset

def _collect_batch(db:Session,job:PipelineJob,slot_id:int,queued:list[dict],root:Path)->dict:
    registered=[];pending=[];errors=[]
    seen_assets=set()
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
            prompt_registered=0
            for info in files:
                try:
                    asset=_register_file(db,job,slot_id,info,root)
                    if asset.id not in seen_assets:
                        registered.append(asset);seen_assets.add(asset.id)
                    prompt_registered+=1
                except FileNotFoundError:
                    pending.append(prompt_id)
            db.commit()
            if prompt_registered==0 and prompt_id not in pending:
                pending.append(prompt_id)
        except Exception as exc:
            db.rollback()
            errors.append({"prompt_id":prompt_id,"error":str(exc)})
    ready=bool(registered) and not pending and not errors
    slot=db.get(EditorialSlot,slot_id)
    if slot and ready:
        slot.status="GENERATED";db.add(slot);db.commit()
    return {
        "slot_id":slot_id,
        "registered_assets":[{"id":a.id,"filename":a.filename,"media_type":a.media_type} for a in registered],
        "pending_prompt_ids":sorted(set(pending)),
        "errors":errors,
        "ready":ready,
    }

def collect_generated_assets(db:Session,job:PipelineJob)->dict:
    try:
        result=json.loads(job.result_json or "{}")
    except Exception:
        result={}
    root=_output_root()

    if result.get("mode")=="comfy_template":
        payload=json.loads(job.payload_json or "{}")
        slot_id=int(payload.get("slot_id") or 0)
        template_id=str(result.get("template_id") or payload.get("template_id") or "")
        registered=[];pending=[];errors=[]
        for item in result.get("queued") or []:
            prompt_id=str(item.get("prompt_id") or "")
            if not prompt_id:
                continue
            try:
                collected=comfy_engine.collect_to_library(
                    db,profile_id=job.profile_id,prompt_id=prompt_id,template_id=template_id
                )
                assets=collected.get("registered_assets") or []
                if not assets:
                    pending.append(prompt_id)
                    continue
                for info in assets:
                    asset=db.get(Asset,int(info["id"]))
                    if not asset:
                        continue
                    link=db.scalar(select(SlotAsset).where(
                        SlotAsset.slot_id==slot_id,SlotAsset.asset_id==asset.id
                    ))
                    if not link:
                        db.add(SlotAsset(
                            slot_id=slot_id,asset_id=asset.id,profile_id=job.profile_id,
                            origin="comfyui",status="CANDIDATE"
                        ))
                    registered.append({"id":asset.id,"filename":asset.filename,"media_type":asset.media_type})
                db.commit()
            except Exception as exc:
                db.rollback();errors.append({"prompt_id":prompt_id,"error":str(exc)})
        ready=bool(registered) and not pending and not errors
        slot=db.get(EditorialSlot,slot_id)
        if slot and ready:
            slot.status="GENERATED";db.add(slot);db.commit()
        return {
            "job_id":job.id,"mode":"comfy_template","slot_id":slot_id,
            "registered_assets":registered,
            "pending_prompt_ids":sorted(set(pending)),
            "errors":errors,"ready_for_quality":ready,
        }

    # New canonical path: one job holds all AI-model slot batches from one LLM planning call.
    slot_batches=result.get("slot_batches")
    if isinstance(slot_batches,list):
        per_slot=[];pending=[];errors=[];registered=[]
        for batch in slot_batches:
            if not isinstance(batch,dict):
                continue
            try:slot_id=int(batch.get("slot_id"))
            except Exception:continue
            row=_collect_batch(db,job,slot_id,batch.get("queued") or [],root)
            per_slot.append(row)
            pending.extend(row["pending_prompt_ids"])
            errors.extend(row["errors"])
            registered.extend(row["registered_assets"])
        ready=bool(per_slot) and all(x.get("ready") for x in per_slot) and not errors
        return {
            "job_id":job.id,
            "mode":"fixed_comfy_session",
            "slots":per_slot,
            "registered_assets":registered,
            "pending_prompt_ids":sorted(set(pending)),
            "errors":errors,
            "ready_for_quality":ready,
        }

    # Legacy compatibility for already-created per-slot generation jobs.
    queued=result.get("queued") or []
    if not queued:
        raise RuntimeError("Job nie zawiera prompt_id z ComfyUI")
    payload=json.loads(job.payload_json or "{}")
    slot_id=int(payload.get("slot_id") or 0)
    row=_collect_batch(db,job,slot_id,queued,root)
    return {
        "job_id":job.id,
        "slot_id":slot_id,
        "registered_assets":row["registered_assets"],
        "pending_prompt_ids":row["pending_prompt_ids"],
        "errors":row["errors"],
        "ready_for_quality":row["ready"],
    }
