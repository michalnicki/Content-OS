from __future__ import annotations
import os
from urllib.parse import urlparse
import httpx

def enabled()->bool:
    return os.getenv("CONTENT_OS_LMSTUDIO_MODEL_MANAGEMENT","").strip().lower() in {"1","true","yes"}

def _native_base()->str:
    raw=os.getenv("LM_STUDIO_NATIVE_BASE_URL","").strip()
    if raw:
        return raw.rstrip("/")
    openai=os.getenv("CONTENT_OS_PLANNER_BASE_URL","http://127.0.0.1:1234/v1").strip().rstrip("/")
    if openai.endswith("/v1"):
        openai=openai[:-3]
    return openai.rstrip("/")

def _headers()->dict:
    token=os.getenv("LM_STUDIO_API_TOKEN","").strip()
    return {"Authorization":f"Bearer {token}"} if token else {}

def managed_model_keys()->list[str]:
    values=[
        os.getenv("CONTENT_OS_PLANNER_MODEL","").strip(),
        os.getenv("CONTENT_OS_VISION_MODEL","").strip(),
        os.getenv("CONTENT_OS_GENERATIVE_QA_MODEL","").strip(),
        os.getenv("CONTENT_OS_EMBEDDING_MODEL","").strip(),
    ]
    out=[]
    for value in values:
        if value and value not in out:
            out.append(value)
    return out

def list_models()->list[dict]:
    r=httpx.get(_native_base()+"/api/v1/models",headers=_headers(),timeout=15)
    r.raise_for_status()
    return r.json().get("models") or []

def loaded_managed()->list[dict]:
    wanted=set(managed_model_keys())
    out=[]
    for model in list_models():
        key=str(model.get("key") or "")
        for instance in model.get("loaded_instances") or []:
            instance_id=str(instance.get("id") or "")
            if key not in wanted and instance_id not in wanted:
                continue
            out.append({
                "model":key,
                "requested_name":instance_id if instance_id in wanted else key,
                "instance_id":instance_id,
                "config":instance.get("config") or {},
                "type":model.get("type"),
            })
    return out

def unload_managed()->dict:
    if not enabled():
        return {"enabled":False,"unloaded":[]}
    unloaded=[];errors=[]
    for item in loaded_managed():
        instance=item["instance_id"]
        if not instance:
            continue
        try:
            r=httpx.post(
                _native_base()+"/api/v1/models/unload",
                headers={**_headers(),"Content-Type":"application/json"},
                json={"instance_id":instance},
                timeout=60,
            )
            r.raise_for_status()
            unloaded.append(item)
        except Exception as exc:
            errors.append({"instance_id":instance,"model":item["model"],"error":str(exc)})
    return {"enabled":True,"unloaded":unloaded,"errors":errors}

def load_model(model:str,context_length:int|None=None)->dict:
    if not enabled() or not model:
        return {"enabled":enabled(),"loaded":False,"model":model}
    # Avoid duplicate instances if JIT or a prior stage already restored it.
    for item in loaded_managed():
        if item["model"]==model or item.get("instance_id")==model or item.get("requested_name")==model:
            return {"enabled":True,"loaded":True,"already_loaded":True,"model":model,"instance_id":item["instance_id"]}
    payload={"model":model,"flash_attention":True,"echo_load_config":True}
    if context_length:
        payload["context_length"]=int(context_length)
    r=httpx.post(
        _native_base()+"/api/v1/models/load",
        headers={**_headers(),"Content-Type":"application/json"},
        json=payload,
        timeout=180,
    )
    r.raise_for_status()
    data=r.json()
    return {"enabled":True,"loaded":True,"model":model,**data}

def restore_for_ai_stage(stage:str)->dict:
    if not enabled():
        return {"enabled":False,"stage":stage,"loaded":[]}
    if stage=="quality":
        candidates=[
            os.getenv("CONTENT_OS_GENERATIVE_QA_MODEL","").strip(),
            os.getenv("CONTENT_OS_VISION_MODEL","").strip(),
        ]
    elif stage in {"research","strategy","plan","copy"}:
        candidates=[os.getenv("CONTENT_OS_PLANNER_MODEL","").strip()]
    elif stage=="embedding":
        candidates=[os.getenv("CONTENT_OS_EMBEDDING_MODEL","").strip()]
    else:
        candidates=[]
    loaded=[]
    for model in candidates:
        if model and model not in [x.get("model") for x in loaded]:
            loaded.append(load_model(model,int(os.getenv("CONTENT_OS_LOCAL_MODEL_CONTEXT","32768") or "32768")))
    return {"enabled":True,"stage":stage,"loaded":loaded}
