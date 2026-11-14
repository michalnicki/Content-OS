from __future__ import annotations
import os
import httpx
from typing import Any
from .integration_base import IntegrationStatus


def base_url(): return os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").strip().rstrip("/")


def status(test: bool = False) -> IntegrationStatus:
    configured = bool(base_url())
    connected = False
    detail = base_url()
    if test:
        try:
            r=httpx.get(f"{base_url()}/system_stats",timeout=4); r.raise_for_status(); connected=True; detail="ComfyUI online"
        except Exception as exc: detail=f"Offline: {exc}"
    return IntegrationStatus("comfyui", "ComfyUI", configured, connected, detail,
                             ["generowanie assetów", "workflow templates", "workflow queue", "historia outputów", "import do Library"])


def object_info(node_class: str | None = None) -> dict[str, Any]:
    path = "/object_info" + (f"/{node_class}" if node_class else "")
    r = httpx.get(f"{base_url()}{path}", timeout=15)
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, dict) else {}


def queue_prompt(workflow: dict[str, Any], client_id: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"prompt": workflow}
    if client_id:
        payload["client_id"] = client_id
    r = httpx.post(f"{base_url()}/prompt", json=payload, timeout=30)
    if not r.is_success:
        detail = r.text.strip()
        try:
            data = r.json()
            if isinstance(data, dict):
                error = data.get("error")
                node_errors = data.get("node_errors")
                parts = []
                if error:
                    parts.append(str(error))
                if node_errors:
                    parts.append(f"node_errors={node_errors}")
                if parts:
                    detail = " | ".join(parts)
        except Exception:
            pass
        raise RuntimeError(f"ComfyUI /prompt HTTP {r.status_code}: {detail or r.reason_phrase}")
    return r.json()


def history(prompt_id: str) -> dict[str, Any]:
    r=httpx.get(f"{base_url()}/history/{prompt_id}",timeout=30)
    r.raise_for_status()
    return r.json()

def extract_output_files(history_payload: dict[str, Any], prompt_id: str) -> list[dict[str, Any]]:
    root=history_payload.get(prompt_id) or history_payload
    outputs=root.get("outputs",{}) if isinstance(root,dict) else {}
    files=[]
    for node_id,node in outputs.items():
        if not isinstance(node,dict): continue
        for key in ("images","gifs","videos"):
            for item in node.get(key,[]) or []:
                if isinstance(item,dict) and item.get("filename"):
                    files.append({
                        "node_id":str(node_id),
                        "kind":key,
                        "filename":item.get("filename"),
                        "subfolder":item.get("subfolder",""),
                        "type":item.get("type","output"),
                    })
    return files


def free_memory(unload_models: bool = True, free_cache: bool = True) -> dict[str, Any]:
    payload={"unload_models":bool(unload_models),"free_memory":bool(free_cache)}
    errors=[]
    for endpoint in ("/free","/api/free"):
        try:
            r=httpx.post(f"{base_url()}{endpoint}",json=payload,timeout=30)
            r.raise_for_status()
            return {"ok":True,"endpoint":endpoint,"payload":payload}
        except Exception as exc:
            errors.append(f"{endpoint}: {exc}")
    return {"ok":False,"errors":errors,"payload":payload}


def fetch_output(info: dict[str, Any]) -> bytes:
    filename = str(info.get("filename") or "").strip()
    if not filename:
        raise ValueError("Brak filename outputu ComfyUI")
    params = {
        "filename": filename,
        "subfolder": str(info.get("subfolder") or ""),
        "type": str(info.get("type") or "output"),
    }
    r = httpx.get(f"{base_url()}/view", params=params, timeout=60)
    r.raise_for_status()
    return r.content


def upload_identity_reference(content: bytes, workspace_id: str, digest: str) -> str:
    """Idempotent content-addressed input upload; never a browser-supplied file path."""
    import hashlib
    name=f'identity-{digest}.png'
    subfolder='content_os_identity/'+hashlib.sha256(workspace_id.encode()).hexdigest()[:20]
    response=httpx.post(base_url()+'/upload/image',files={'image':(name,content,'image/png')},
                        data={'type':'input','subfolder':subfolder,'overwrite':'true'},timeout=60)
    response.raise_for_status()
    receipt=response.json()
    if receipt.get('name')!=name or receipt.get('subfolder')!=subfolder:
        raise ValueError('Comfy reference upload receipt does not match its content-addressed key')
    return subfolder+'/'+name
