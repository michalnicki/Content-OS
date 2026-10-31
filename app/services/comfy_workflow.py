from __future__ import annotations
import copy
import json
import os
from pathlib import Path
from typing import Any

from . import comfyui_api

ROOT = Path(__file__).resolve().parents[2]

def workflow_path() -> Path:
    return Path(os.getenv("COMFYUI_MODEL_WORKFLOW_FILE", ROOT / "workflows" / "modelka_api.json"))

def load_fixed_workflow() -> dict[str, Any]:
    path = workflow_path()
    if not path.exists():
        raise RuntimeError(f"Brak stałego workflow ComfyUI: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Workflow ComfyUI musi być obiektem JSON API")
    return data

def _replace(value: Any, mapping: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {k: _replace(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace(v, mapping) for v in value]
    if isinstance(value, str):
        if value in mapping:
            return mapping[value]
        out = value
        for token, replacement in mapping.items():
            if isinstance(replacement, (str, int, float)):
                out = out.replace(token, str(replacement))
        return out
    return value

def render_workflow(*, positive: str, negative: str = "", seed: int | None = None,
                    filename_prefix: str = "content_os") -> dict[str, Any]:
    base = copy.deepcopy(load_fixed_workflow())
    mapping = {
        "{{POSITIVE_PROMPT}}": positive,
        "{{NEGATIVE_PROMPT}}": negative,
        "{{SEED}}": int(seed if seed is not None else -1),
        "{{FILENAME_PREFIX}}": filename_prefix,
    }
    rendered = _replace(base, mapping)
    text = json.dumps(rendered, ensure_ascii=False)
    unresolved = [x for x in mapping if x in text]
    if unresolved:
        raise ValueError("Niepodmienione sloty workflow: " + ", ".join(unresolved))
    return rendered

def queue_batch(prompt_batch: dict, session_id: int, slot_id: int) -> list[dict]:
    queued = []
    global_negative = str(prompt_batch.get("global_negative") or "")
    for i, item in enumerate(prompt_batch.get("items") or []):
        positive = str(item.get("positive") or "").strip()
        if not positive:
            continue
        negative = " ".join(x for x in [global_negative, str(item.get("negative") or "")] if x).strip()
        seed = item.get("seed_hint")
        prefix = f"content_os/s{session_id}/slot{slot_id}/{item.get('key') or f'shot-{i+1:02d}'}"
        workflow = render_workflow(
            positive=positive,
            negative=negative,
            seed=int(seed) if isinstance(seed, int) else None,
            filename_prefix=prefix,
        )
        result = comfyui_api.queue_prompt(workflow, client_id=f"content-os-{session_id}")
        queued.append({
            "key": item.get("key") or f"shot-{i+1:02d}",
            "prompt_id": result.get("prompt_id"),
            "number": result.get("number"),
            "seed_hint": seed,
            "notes": item.get("notes", ""),
        })
    if not queued:
        raise RuntimeError("Batch nie zawierał żadnych poprawnych promptów")
    return queued
