from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EditorialSlot, PipelineJob, Profile, SlotAsset
from . import media_intelligence, prompt_agent, comfy_workflow, comfy_engine, lmstudio_manager

def execute_media_job(db: Session, job: PipelineJob) -> dict:
    payload = json.loads(job.payload_json or "{}")
    profile = db.get(Profile, job.profile_id)
    if not profile:
        raise RuntimeError(f"Brak profilu {job.profile_id}")

    mode = payload.get("mode")
    slot=None
    slot_id=0
    if mode in {"existing_media","fixed_comfy_workflow","comfy_template"}:
        slot_id=int(payload.get("slot_id") or 0)
        slot=db.get(EditorialSlot,slot_id)
        if not slot:
            raise RuntimeError(f"Brak EditorialSlot {slot_id}")

    if mode == "existing_media":
        result = media_intelligence.select_for_slot(db, slot)
        selected_ids={x["asset_id"] for x in (result.get("selected") or [])}
        for rank, item in enumerate(result.get("candidates") or result.get("selected") or [], start=1):
            existing = db.scalar(select(SlotAsset).where(SlotAsset.slot_id == slot.id, SlotAsset.asset_id == item["asset_id"]))
            row = existing or SlotAsset(slot_id=slot.id, asset_id=item["asset_id"], profile_id=slot.profile_id)
            row.origin = "library"
            row.status = "SELECTED" if item["asset_id"] in selected_ids else "CANDIDATE"
            row.relevance_score = float(item.get("relevance") or 0)
            row.quality_score = float(item.get("quality_score") or 0)
            row.final_score = float(item.get("score") or 0)
            row.rank = rank
            row.detail_json = json.dumps(item, ensure_ascii=False)
            db.add(row)
        slot.status = "MEDIA_SELECTED" if result["coverage"] == "good" else "MEDIA_GAP"
        db.commit()
        return result

    if mode == "fixed_comfy_session":
        slot_ids=[int(x) for x in (payload.get("slot_ids") or [])]
        slots=[]
        for sid in slot_ids:
            current=db.get(EditorialSlot,sid)
            if current and current.session_id==job.session_id:
                slots.append(current)
        if not slots:
            raise RuntimeError("Sesja generatywna nie ma poprawnych slotów")

        profile_payload={
            "id":profile.id,
            "name":profile.name,
            "description":profile.description,
            "tone_prompt":profile.tone_prompt,
        }
        slot_payloads=[{
            "id":x.id,
            "theme":x.theme,
            "format":x.format,
            "objective":x.objective,
            "content_tier":x.content_tier,
            "scheduled_for":x.scheduled_for.isoformat(),
            "rationale":x.rationale,
            "creative_brief":json.loads(x.creative_brief_json or "{}"),
        } for x in slots]

        try:
            progress=json.loads(job.result_json or "{}")
        except Exception:
            progress={}
        if not isinstance(progress,dict) or progress.get("mode")!="fixed_comfy_session":
            progress={"mode":"fixed_comfy_session","prompt_plan":None,"slot_batches":[]}

        plan=progress.get("prompt_plan")
        if not isinstance(plan,dict):
            lmstudio_manager.restore_for_ai_stage("plan")
            plan=prompt_agent.build_session_prompt_batch(slot_payloads,profile_payload)
            progress["prompt_plan"]=plan
            job.result_json=json.dumps(progress,ensure_ascii=False)
            db.add(job);db.commit()

        # Prompt planning is complete. Free Content OS local models before ComfyUI starts using VRAM.
        gpu_release=lmstudio_manager.unload_managed()

        by_slot={int(x.get("slot_id")):x for x in (plan.get("slots") or []) if isinstance(x,dict) and x.get("slot_id") is not None}
        queued_ids={int(x.get("slot_id")) for x in (progress.get("slot_batches") or []) if isinstance(x,dict) and x.get("slot_id") is not None}
        for slot in slots:
            if slot.id in queued_ids:
                slot.status="GENERATING"
                continue
            batch=by_slot.get(slot.id)
            if not batch:
                raise RuntimeError(f"Brak prompt batch dla slotu {slot.id}")
            queued=comfy_workflow.queue_batch(batch,session_id=job.session_id,slot_id=slot.id)
            progress.setdefault("slot_batches",[]).append({
                "slot_id":slot.id,
                "prompt_batch":batch,
                "queued":queued,
            })
            slot.status="GENERATING"
            job.result_json=json.dumps(progress,ensure_ascii=False)
            db.add(slot);db.add(job);db.commit()

        return {
            "mode":"fixed_comfy_session",
            "slot_batches":progress.get("slot_batches") or [],
            "slot_count":len(slots),
            "gpu_release":gpu_release,
            "workflow_policy":"single_fixed_workflow_prompt_substitution_only",
            "one_llm_call_for_session":True,
        }

    if mode == "comfy_template":
        template_id=str(payload.get("template_id") or "").strip()
        if not template_id:
            raise RuntimeError("Profil generatywny nie ma ustawionego generation_template_id")
        slot_payload = {
            "id": slot.id,
            "theme": slot.theme,
            "format": slot.format,
            "objective": slot.objective,
            "content_tier": slot.content_tier,
            "scheduled_for": slot.scheduled_for.isoformat(),
            "rationale": slot.rationale,
            "creative_brief": json.loads(slot.creative_brief_json or "{}"),
        }
        profile_payload = {
            "id": profile.id,
            "name": profile.name,
            "description": profile.description,
            "tone_prompt": profile.tone_prompt,
        }
        lmstudio_manager.restore_for_ai_stage("plan")
        batch = prompt_agent.build_generic_prompt_batch(slot_payload, profile_payload, candidates=4)
        lmstudio_manager.unload_managed()
        queued=[]
        global_negative=str(batch.get("global_negative") or "")
        for i,item in enumerate(batch.get("items") or []):
            positive=str(item.get("positive") or "").strip()
            if not positive:
                continue
            negative=" ".join(x for x in [global_negative,str(item.get("negative") or "")] if x).strip()
            result=comfy_engine.submit(
                template_id,
                positive_prompt=positive,
                negative_prompt=negative,
                seed=item.get("seed_hint") if isinstance(item.get("seed_hint"),int) else None,
                filename_prefix=f"content_os/s{job.session_id}/slot{slot.id}/{item.get('key') or f'variant-{i+1:02d}'}",
                client_id=f"content-os-{job.session_id}",
            )
            queued.append({
                "key":item.get("key") or f"variant-{i+1:02d}",
                "prompt_id":result.get("prompt_id"),
                "number":result.get("number"),
                "notes":item.get("notes",""),
            })
        if not queued:
            raise RuntimeError("Generic ComfyUI prompt batch nie utworzył żadnego joba")
        slot.status="GENERATING"
        db.commit()
        return {
            "slot_id":slot.id,
            "mode":"comfy_template",
            "template_id":template_id,
            "prompt_batch":batch,
            "queued":queued,
        }

    if mode == "fixed_comfy_workflow":
        slot_payload = {
            "id": slot.id,
            "theme": slot.theme,
            "format": slot.format,
            "objective": slot.objective,
            "content_tier": slot.content_tier,
            "scheduled_for": slot.scheduled_for.isoformat(),
            "rationale": slot.rationale,
            "creative_brief": json.loads(slot.creative_brief_json or "{}"),
        }
        profile_payload = {
            "id": profile.id,
            "name": profile.name,
            "description": profile.description,
            "tone_prompt": profile.tone_prompt,
        }
        count = 18 if slot.format == "carousel" else 12
        lmstudio_manager.restore_for_ai_stage("plan")
        batch = prompt_agent.build_prompt_batch(slot_payload, profile_payload, candidates=count)
        lmstudio_manager.unload_managed()
        queued = comfy_workflow.queue_batch(batch, session_id=job.session_id, slot_id=slot.id)
        slot.status = "GENERATING"
        db.commit()
        return {
            "slot_id": slot.id,
            "mode": mode,
            "prompt_batch": batch,
            "queued": queued,
            "workflow_policy": "single_fixed_workflow_prompt_substitution_only",
        }

    raise RuntimeError(f"Nieobsługiwany tryb media job: {mode}")
