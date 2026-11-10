from __future__ import annotations

import copy
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ingest import IMAGE_EXTS, VIDEO_EXTS, sha256_file
from ..models import Asset
from . import comfyui_api

ROOT = Path(__file__).resolve().parents[2]
_TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_TEMPLATE_ID_RE = re.compile(r"^[a-zA-Z0-9 _().-]{1,80}$")


def workflow_dir() -> Path:
    return Path(os.getenv("COMFYUI_WORKFLOW_DIR", ROOT / "workflows" / "comfyui")).expanduser()


def generated_dir() -> Path:
    return Path(os.getenv("CONTENT_OS_GENERATED_DIR", ROOT / "generated")).expanduser()


def _safe_template_id(template_id: str) -> str:
    value = str(template_id or "").strip()
    if not _TEMPLATE_ID_RE.fullmatch(value) or ".." in value or "/" in value or "\\" in value:
        raise ValueError("Nieprawidłowy template_id ComfyUI")
    return value


def _template_path(template_id: str) -> Path:
    template_id = _safe_template_id(template_id)
    path = workflow_dir() / f"{template_id}.json"
    if path.is_file():
        return path
    # Backward-compatible alias for the existing model workflow.
    if template_id == "modelka":
        legacy = Path(os.getenv("COMFYUI_MODEL_WORKFLOW_FILE", ROOT / "workflows" / "modelka_api.json"))
        if legacy.is_file():
            return legacy
    raise FileNotFoundError(f"Nie znaleziono workflow ComfyUI: {template_id}")


def _metadata(path: Path) -> dict[str, Any]:
    sidecar = path.with_suffix(".meta.json")
    if not sidecar.is_file():
        return {}
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Workflow {path.name} musi być obiektem JSON API")
    return data


def _tokens(data: dict[str, Any]) -> list[str]:
    text = json.dumps(data, ensure_ascii=False)
    return sorted(set(_TOKEN_RE.findall(text)))


def list_templates() -> list[dict[str, Any]]:
    root = workflow_dir()
    rows: list[dict[str, Any]] = []
    if root.is_dir():
        for path in sorted(root.glob("*.json")):
            if path.name.endswith(".meta.json"):
                continue
            try:
                workflow = _load(path)
            except Exception as exc:
                rows.append({
                    "id": path.stem,
                    "name": path.stem,
                    "valid": False,
                    "error": str(exc),
                    "slots": [],
                })
                continue
            meta = _metadata(path)
            rows.append({
                "id": path.stem,
                "name": str(meta.get("name") or path.stem.replace("_", " ").title()),
                "description": str(meta.get("description") or ""),
                "category": str(meta.get("category") or "image"),
                "valid": True,
                "slots": _tokens(workflow),
                "defaults": meta.get("defaults") if isinstance(meta.get("defaults"), dict) else {},
                "model_control": meta.get("model_control") if isinstance(meta.get("model_control"), dict) else {},
            })

    legacy = Path(os.getenv("COMFYUI_MODEL_WORKFLOW_FILE", ROOT / "workflows" / "modelka_api.json"))
    if legacy.is_file() and not any(x["id"] == "modelka" for x in rows):
        try:
            rows.append({
                "id": "modelka",
                "name": "Modelka · legacy workflow",
                "description": "Istniejący stały workflow AI creator.",
                "category": "image",
                "valid": True,
                "slots": _tokens(_load(legacy)),
            })
        except Exception:
            pass
    return rows


def _choice_list(payload: dict[str, Any], node_class: str, input_name: str) -> list[str]:
    node = payload.get(node_class)
    if not isinstance(node, dict):
        return []
    inputs = node.get("input")
    required = inputs.get("required") if isinstance(inputs, dict) else None
    spec = required.get(input_name) if isinstance(required, dict) else None
    if not isinstance(spec, list) or not spec:
        return []
    values = spec[0]
    return [str(x) for x in values] if isinstance(values, list) else []


def generation_options() -> dict[str, Any]:
    payload = comfyui_api.object_info()
    return {
        "unet_models": _choice_list(payload, "UNETLoader", "unet_name"),
        "checkpoints": _choice_list(payload, "CheckpointLoaderSimple", "ckpt_name"),
        "vae_models": _choice_list(payload, "VAELoader", "vae_name"),
        "clip_models": _choice_list(payload, "CLIPLoader", "clip_name"),
        "loras": _choice_list(payload, "LoraLoader", "lora_name"),
        "samplers": _choice_list(payload, "KSampler", "sampler_name"),
        "schedulers": _choice_list(payload, "KSampler", "scheduler"),
    }


def _replace(value: Any, mapping: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {k: _replace(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace(v, mapping) for v in value]
    if not isinstance(value, str):
        return value

    if value in mapping:
        return mapping[value]

    out = value
    for token, replacement in mapping.items():
        if isinstance(replacement, (str, int, float, bool)):
            out = out.replace(token, str(replacement))
    return out


def render_template(
    template_id: str,
    *,
    positive_prompt: str = "",
    negative_prompt: str = "",
    seed: int | None = None,
    filename_prefix: str = "content_os",
    width: int | None = None,
    height: int | None = None,
    inputs: dict[str, str | int | float | bool] | None = None,
    _frozen_template: dict | None = None,
) -> dict[str, Any]:
    base = copy.deepcopy(_frozen_template if _frozen_template is not None else _load(_template_path(template_id)))
    # A manual generation must consume the current request, never a hard-coded
    # prompt left in a locally edited workflow export.
    if "POSITIVE_PROMPT" not in _tokens(base):
        raise ValueError("Workflow nie ma slotu {{POSITIVE_PROMPT}}. Zaktualizuj szablon ComfyUI.")
    effective_seed = int(seed) if seed is not None else secrets.randbelow(2**63)
    mapping: dict[str, Any] = {
        "{{POSITIVE_PROMPT}}": positive_prompt,
        "{{NEGATIVE_PROMPT}}": negative_prompt,
        "{{SEED}}": effective_seed,
        "{{FILENAME_PREFIX}}": filename_prefix,
    }
    if width is not None:
        mapping["{{WIDTH}}"] = int(width)
    if height is not None:
        mapping["{{HEIGHT}}"] = int(height)
    for key, value in (inputs or {}).items():
        token = str(key).strip().upper()
        if not token:
            continue
        if not token.startswith("{{"):
            token = "{{" + token.strip("{}") + "}}"
        if token in {"{{POSITIVE_PROMPT}}", "{{NEGATIVE_PROMPT}}", "{{SEED}}", "{{FILENAME_PREFIX}}"}:
            raise ValueError("Reserved ComfyUI slot cannot be overwritten through inputs: " + token)
        mapping[token] = value

    rendered = _replace(base, mapping)
    unresolved = _tokens(rendered)
    if unresolved:
        raise ValueError("Workflow wymaga jeszcze slotów: " + ", ".join(unresolved))
    return rendered


def submit(
    template_id: str,
    *,
    positive_prompt: str = "",
    negative_prompt: str = "",
    seed: int | None = None,
    filename_prefix: str = "content_os",
    width: int | None = None,
    height: int | None = None,
    inputs: dict[str, str | int | float | bool] | None = None,
    client_id: str | None = None,
    manual_limits: bool = False,
    _frozen_template: dict | None = None,
) -> dict[str, Any]:
    workflow = render_template(
        template_id,
        positive_prompt=positive_prompt,
        negative_prompt=negative_prompt,
        seed=seed,
        filename_prefix=filename_prefix,
        width=width,
        height=height,
        inputs=inputs,
        _frozen_template=_frozen_template,
    )
    if manual_limits:
        # Local GPU guardrails are enforced on the actual rendered graph.
        # The browser is not a trust boundary (custom API requests are possible).
        for node in workflow.values():
            if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
                continue
            node_inputs = node["inputs"]
            dimensions = [node_inputs.get("width"), node_inputs.get("height")]
            if all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in dimensions):
                w, h = dimensions
                if w > 1536 or h > 1536 or w * h > 1600000:
                    raise ValueError("Limit ręcznej generacji: maks. 1536 px na bok i 1,6 MP.")
            batch = node_inputs.get("batch_size")
            if batch is not None and (isinstance(batch, bool) or not isinstance(batch, int) or batch < 1 or batch > 2):
                raise ValueError("Limit ręcznej generacji: maksymalnie 2 obrazy na zadanie.")
    # Keep a local snapshot of exactly what was submitted, rather than assuming
    # the requested text was rendered unchanged by the workflow.
    template = _frozen_template if _frozen_template is not None else _load(_template_path(template_id))
    def rendered_prompt(slot: str) -> str:
        texts = []
        for node_id, node in template.items():
            if not isinstance(node, dict):
                continue
            template_text = (node.get("inputs") or {}).get("text")
            if not isinstance(template_text, str) or "{{" + slot + "}}" not in template_text:
                continue
            resolved = (workflow.get(node_id, {}).get("inputs") or {}).get("text")
            if isinstance(resolved, str):
                texts.append(resolved)
        return "\n".join(texts)

    resolved_seed = next((
        node["inputs"]["seed"]
        for node in workflow.values()
        if isinstance(node, dict) and isinstance(node.get("inputs"), dict)
        and isinstance(node["inputs"].get("seed"), int)
    ), seed)
    workflow_prompt_nodes = [
        {"node_id": node_id, "class_type": node.get("class_type"), "text": node["inputs"]["text"]}
        for node_id, node in workflow.items()
        if isinstance(node, dict) and node.get("class_type") == "CLIPTextEncode"
        and isinstance(node.get("inputs"), dict)
        and isinstance(node["inputs"].get("text"), str)
    ]
    template_fixed_prompt_nodes = [
        node_id for node_id, node in template.items()
        if isinstance(node, dict) and node.get("class_type") == "CLIPTextEncode"
        and isinstance(node.get("inputs"), dict)
        and isinstance(node["inputs"].get("text"), str)
        and node["inputs"]["text"].strip()
        and "{{POSITIVE_PROMPT}}" not in node["inputs"]["text"]
        and "{{NEGATIVE_PROMPT}}" not in node["inputs"]["text"]
    ]
    result = comfyui_api.queue_prompt(workflow, client_id=client_id)
    prompt_id = str(result.get("prompt_id") or "")
    if not prompt_id:
        raise RuntimeError("ComfyUI nie zwróciło prompt_id")
    return {
        "template_id": template_id,
        "prompt_id": prompt_id,
        "number": result.get("number"),
        "status": "queued",
        "generation_debug": {
            "user_prompt": positive_prompt,
            "final_positive_prompt": rendered_prompt("POSITIVE_PROMPT"),
            "final_negative_prompt": rendered_prompt("NEGATIVE_PROMPT"),
            "workflow": template_id,
            "seed": resolved_seed,
            "additional_instructions_source": "workflow_template" if (
                rendered_prompt("POSITIVE_PROMPT") != positive_prompt
                or rendered_prompt("NEGATIVE_PROMPT") != negative_prompt
                or template_fixed_prompt_nodes
            ) else "none",
            "workflow_prompt_nodes": workflow_prompt_nodes,
            "fixed_instruction_node_ids": template_fixed_prompt_nodes,
            "settings": {
                "width": width, "height": height,
                "inputs": {k: v for k, v in (inputs or {}).items()},
            },
        },
    }


def inspect(prompt_id: str) -> dict[str, Any]:
    payload = comfyui_api.history(prompt_id)
    root = payload.get(prompt_id) if isinstance(payload, dict) else None
    files = comfyui_api.extract_output_files(payload, prompt_id)
    status = "completed" if files else "pending"
    if isinstance(root, dict):
        comfy_status = root.get("status")
        if isinstance(comfy_status, dict):
            if comfy_status.get("completed") is True:
                status = "completed" if files else "completed_no_outputs"
            elif comfy_status.get("status_str"):
                status = str(comfy_status["status_str"])
    return {"prompt_id": prompt_id, "status": status, "outputs": files}


def _safe_output_name(info: dict[str, Any]) -> str:
    name = Path(str(info.get("filename") or "")).name
    if not name or name in {".", ".."}:
        raise ValueError("ComfyUI zwróciło nieprawidłową nazwę pliku")
    return name


def collect_to_library(
    db: Session,
    *,
    profile_id: str,
    prompt_id: str,
    template_id: str = "",
    generation_metadata: dict | None = None,
    single_image: bool = False,
) -> dict[str, Any]:
    state = inspect(prompt_id)
    outputs = state["outputs"]
    if not outputs:
        return {**state, "registered_assets": []}

    if single_image and (len(outputs)!=1 or outputs[0].get('kind')!='images' or Path(outputs[0]['filename']).suffix.lower() not in IMAGE_EXTS):
        raise ValueError('Identity still workflow must return exactly one image')
    target = (generated_dir() / profile_id / prompt_id).resolve()
    target.mkdir(parents=True, exist_ok=True)
    root = generated_dir().resolve()
    target.relative_to(root)

    registered: list[dict[str, Any]] = []
    for info in outputs:
        filename = _safe_output_name(info)
        dest = (target / filename).resolve()
        dest.relative_to(root)
        payload = comfyui_api.fetch_output(info)
        if generation_metadata and dest.exists():
            import hashlib
            if sha256_file(dest)!=hashlib.sha256(payload).hexdigest():
                raise ValueError('Committed Comfy output bytes changed; preserve the existing Asset and reconcile')
        part = dest.with_suffix(dest.suffix + ".part")
        part.write_bytes(payload)
        part.replace(dest)

        digest = sha256_file(dest)
        asset = db.scalar(select(Asset).where(
            Asset.profile_id == profile_id,
            Asset.content_hash == digest,
        ))
        generation_tags = ["generated", "comfyui", f"prompt:{prompt_id}"]
        if template_id:
            generation_tags.append(f"template:{template_id}")
        metadata = {
            "generated_metadata_version": 1,
            "generation": {
                "source": "comfyui",
                "prompt_id": prompt_id,
                "template_id": template_id,
            },
            "vision": {
                "subject": "Generated media",
                "tags": generation_tags,
                "issues": [],
                "suggested_formats": [],
            },
        }

        if generation_metadata:
            metadata['generation'].update(generation_metadata)
            if asset:
                previous=json.loads(asset.tags or '{}')
                previous=previous.get('generation',{}) if isinstance(previous,dict) else {}
                if previous.get('fingerprint')!=generation_metadata.get('fingerprint'):
                    raise ValueError('Output collides with another Asset generation; reconcile rather than overwrite provenance')
                registered.append({'id':asset.id,'filename':asset.filename,'media_type':asset.media_type,'source':asset.source,'path':asset.path})
                continue
        if not asset:
            suffix = dest.suffix.lower()
            media_type = "video" if suffix in VIDEO_EXTS else "image"
            asset = Asset(
                profile_id=profile_id,
                source="comfyui",
                path=str(dest),
                filename=dest.name,
                media_type=media_type,
                content_hash=digest,
                tags=json.dumps(metadata, ensure_ascii=False),
            )
            db.add(asset)
            db.flush()
        else:
            try:
                existing = json.loads(asset.tags or "[]")
            except Exception:
                existing = []
            if isinstance(existing, dict):
                existing.setdefault("generation", {}).update(metadata["generation"])
                vision=existing.setdefault("vision", {})
                vision.setdefault("subject", metadata["vision"]["subject"])
                vision["tags"]=list(dict.fromkeys([*(vision.get("tags") or []), *generation_tags]))
                asset.tags=json.dumps(existing,ensure_ascii=False)
            else:
                asset.tags=json.dumps(metadata,ensure_ascii=False)
            db.add(asset)

        registered.append({
            "id": asset.id,
            "filename": asset.filename,
            "media_type": asset.media_type,
            "source": asset.source,
            "path": asset.path,
        })

    db.commit()
    return {**state, "registered_assets": registered}
