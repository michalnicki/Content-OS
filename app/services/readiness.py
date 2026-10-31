from __future__ import annotations
import os
import shutil
from pathlib import Path

from ..research import provider_statuses
from . import comfy_workflow, embedding_service, scheduler, autonomy, mobile_review, db_migrations, generative_qa, lmstudio_manager, master_archive
from ..database import engine
from .integrations import all_statuses

def build_readiness()->dict:
    items=[]
    planner=bool(os.getenv("CONTENT_OS_PLANNER_MODEL","").strip())
    vision=bool(os.getenv("CONTENT_OS_VISION_MODEL","").strip())
    embeddings=embedding_service.available()
    workflow=comfy_workflow.workflow_path()
    output_raw=os.getenv("COMFYUI_OUTPUT_DIR","").strip()
    output=Path(output_raw) if output_raw else None
    for key,label,ready,detail,required in [
        ("planner","Local planner / copy",planner,os.getenv("CONTENT_OS_PLANNER_MODEL","") or "CONTENT_OS_PLANNER_MODEL missing",True),
        ("vision","Local Vision QA",vision,os.getenv("CONTENT_OS_VISION_MODEL","") or "CONTENT_OS_VISION_MODEL missing",True),
        ("embeddings","Semantic embeddings",embeddings,os.getenv("CONTENT_OS_EMBEDDING_MODEL","") or "optional but recommended",False),
        ("ffmpeg","Video / Reel preview",bool(shutil.which(os.getenv("FFMPEG_BIN","ffmpeg"))),os.getenv("FFMPEG_BIN","ffmpeg"),False),
        ("comfy_workflow","Fixed ComfyUI workflow",workflow.exists(),str(workflow),False),
        ("comfy_output","ComfyUI output folder",bool(output and output.exists()),str(output) if output else "COMFYUI_OUTPUT_DIR missing",False),
        ("generative_qa","Generated-image QA",generative_qa.available(),os.getenv("CONTENT_OS_GENERATIVE_QA_MODEL","") or os.getenv("CONTENT_OS_VISION_MODEL","") or "uses Vision model",False),
        ("identity_reference","AI model identity reference",bool(os.getenv("CONTENT_OS_IDENTITY_REFERENCE_IMAGE","").strip() and Path(os.getenv("CONTENT_OS_IDENTITY_REFERENCE_IMAGE","")).is_file()),os.getenv("CONTENT_OS_IDENTITY_REFERENCE_IMAGE","") or "optional; identity score disabled without it",False),
        ("lmstudio_gpu_handoff","LM Studio GPU handoff",lmstudio_manager.enabled(),"automatic LM Studio unload/load before and after ComfyUI" if lmstudio_manager.enabled() else "optional; enable after local LM Studio v1 API verification",False),
        ("master_archive","Generated master Drive archive",master_archive.enabled(),"background archive enabled" if master_archive.enabled() else "optional; verify Drive folder then enable",False),
    ]:
        items.append({"key":key,"label":label,"ready":bool(ready),"detail":detail,"required":required})
    integrations=all_statuses(test=False)
    for x in integrations:
        items.append({
            "key":"integration:"+x["key"],"label":x["name"],"ready":bool(x["configured"]),
            "detail":x.get("detail",""),"required":False
        })
    research=provider_statuses()
    ready_research=[x["key"] for x in research if x["available"]]
    migration=db_migrations.status(engine)
    items.append({
        "key":"database_migrations","label":"Database schema",
        "ready":bool(migration.get("up_to_date")),"detail":f"v{migration.get('current',0)} / v{migration.get('latest',0)}",
        "required":True
    })
    required_blockers=[x for x in items if x["required"] and not x["ready"]]
    return {
        "ready_for_planning":planner and vision,
        "ready_for_autonomy":autonomy.enabled() and planner and vision,
        "autonomy_enabled":autonomy.enabled(),
        "autopublish_enabled":scheduler.enabled(),
        "telegram_review_enabled":mobile_review.enabled(),
        "research_available":ready_research,
        "items":items,
        "blockers":required_blockers,
    }
