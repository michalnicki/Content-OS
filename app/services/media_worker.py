from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EditorialSlot, PipelineJob, Profile, SlotAsset
from . import media_intelligence, prompt_agent, comfy_workflow

def execute_media_job(db: Session, job: PipelineJob) -> dict:
    payload = json.loads(job.payload_json or "{}")
    slot_id = int(payload.get("slot_id") or 0)
    slot = db.get(EditorialSlot, slot_id)
    if not slot:
        raise RuntimeError(f"Brak EditorialSlot {slot_id}")
    profile = db.get(Profile, job.profile_id)
    if not profile:
        raise RuntimeError(f"Brak profilu {job.profile_id}")

    mode = payload.get("mode")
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

    if mode == "fixed_comfy_workflow":
        slot_payload = {
            "id": slot.id,
            "theme": slot.theme,
            "format": slot.format,
            "objective": slot.objective,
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
        batch = prompt_agent.build_prompt_batch(slot_payload, profile_payload, candidates=count)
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
