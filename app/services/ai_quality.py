"""Local AI Quality Gate for images.

Technical checks are deterministic; semantic assessment requires a running
OpenAI-compatible local vision server (LM Studio, etc). Never fabricate AI results.
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageOps, ImageStat, ImageFilter, UnidentifiedImageError, __version__ as PILLOW_VERSION

from . import google_drive_api, lmstudio_chat


def resolve_image(asset) -> Path:
    if asset.source == "google_drive" and asset.path.startswith("drive:"):
        return google_drive_api.thumbnail_file(asset.path[6:])
    path = Path(asset.path)
    if not path.is_file():
        raise FileNotFoundError(f"Brak pliku: {path}")
    return path


def technical_quality(path: Path, source_width: int | None = None, source_height: int | None = None) -> dict[str, Any]:
    with Image.open(path) as original:
        img = ImageOps.exif_transpose(original).convert("RGB")
        analyzed_width, analyzed_height = img.size
        width = int(source_width or analyzed_width)
        height = int(source_height or analyzed_height)
        sample = img.copy()
        sample.thumbnail((1024, 1024))
        gray = ImageOps.grayscale(sample)
        stat = ImageStat.Stat(gray)
        brightness = stat.mean[0]
        contrast = stat.stddev[0]
        # Edge energy provides a useful warning, not an absolute sharpness score.
        edges = gray.filter(ImageFilter.FIND_EDGES)
        edge_stat = ImageStat.Stat(edges)
        edge_energy = edge_stat.stddev[0]
        resolution = min(1.0, (width * height) / (1920 * 1080))
        exposure = max(0.0, 1.0 - abs(brightness - 125.0) / 125.0)
        contrast_score = min(1.0, contrast / 55.0)
        sharpness_proxy = min(1.0, edge_energy / 35.0)
        score = round(100 * (0.30 * resolution + 0.25 * exposure + 0.20 * contrast_score + 0.25 * sharpness_proxy), 1)
        warnings = []
        if width < 720 or height < 720:
            warnings.append("Niska rozdzielczość")
        if brightness < 45:
            warnings.append("Możliwe niedoświetlenie")
        if brightness > 215:
            warnings.append("Możliwe prześwietlenie")
        if edge_energy < 7:
            warnings.append("Mało detali / możliwa nieostrość")
        return {
            "width": width, "height": height, "analyzed_width": analyzed_width, "analyzed_height": analyzed_height, "brightness": round(brightness, 1),
            "contrast": round(contrast, 1), "edge_energy": round(edge_energy, 1),
            "technical_score": score, "warnings": warnings,
            "note": "Wynik techniczny jest heurystyką, nie oceną estetyczną ani semantyczną.",
        }


def vision_quality(path: Path, profile_description: str = "", *, evaluation_context=None, rubric=None) -> dict[str, Any]:
    compat_base = os.getenv("CONTENT_OS_VISION_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
    native_base = os.getenv("LM_STUDIO_NATIVE_BASE_URL", "").rstrip("/")
    if not native_base:
        native_base = compat_base[:-3].rstrip("/") if compat_base.endswith("/v1") else compat_base
    model = os.getenv("CONTENT_OS_VISION_MODEL", "").strip()
    if not model:
        raise RuntimeError("Ustaw CONTENT_OS_VISION_MODEL na nazwę lokalnego modelu vision w .env")

    # QA does not need full-resolution input or chain-of-thought. Smaller images
    # materially reduce VLM prefill time while preserving enough detail for
    # composition, subject and publishability checks.
    with Image.open(path) as original:
        im = ImageOps.exif_transpose(original).convert("RGB")
        im.thumbnail((768, 768))
        buffer = io.BytesIO()
        im.save(buffer, "JPEG", quality=78, optimize=True)
    image_url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    prompt = (
        "Jesteś modułem Media Intelligence w Content OS. Profil może dawać kontekst, ale NIE jest dowodem tego, co widać. "
        "Profil: " + profile_description[:500] + ". "
        "Oceń WYŁĄCZNIE widoczną zawartość obrazu i zwróć WYŁĄCZNIE JSON z polami: "
        "subject (1 krótkie zdanie, rzeczowy opis wyłącznie tego co faktycznie widać), "
        "tags (3-10 krótkich tagów opisujących wyłącznie widoczne obiekty, cechy, kolorystykę lub typ sceny), "
        "composition_score (liczba 0-100), "
        "aesthetic_score (liczba 0-100), "
        "publishability_score (liczba 0-100), "
        "issues (lista wyłącznie WIDOCZNYCH problemów wizualnych lub publikacyjnych; jeśli brak istotnych problemów, zwróć []), "
        "suggested_formats (lista z photo, carousel, reel tylko jeśli wynika to z samego obrazu). "
        "Zakazane: wymyślanie przepisu, składników, właściwości zdrowotnych, okazji, lokalizacji, marki, intencji autora, "
        "stylu życia, 'domowej kuchni', trendu lub przeznaczenia, jeśli nie da się tego bezpośrednio stwierdzić z pikseli. "
        "Nie uznawaj braku nazwy dania, przepisu, składników ani kontekstu marki za problem obrazu. "
        "Nie oceniaj tła jako problemu tylko dlatego, że zawiera drugi obiekt; zgłaszaj je tylko, gdy realnie rozprasza, "
        "zasłania główny temat, psuje kompozycję albo obniża czytelność. "
        "Nie opisuj toku rozumowania."
    )
    if evaluation_context is not None:
        from . import visual_rubrics
        for field in ('composition_score','aesthetic_score','publishability_score'):
            prompt=prompt.replace(field+' (liczba 0-100), ','')
        prompt=prompt.replace('intencji autora, ','')
        prompt += visual_rubrics.prompt(evaluation_context, rubric)
    headers = {}
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload = {
        "model": model,
        "input": [
            {"type": "text", "content": prompt},
            {"type": "image", "data_url": image_url},
        ],
        "reasoning": "off",
        "temperature": 0,
        "max_output_tokens": 2400 if evaluation_context is not None else 360,
        "context_length": 16384 if evaluation_context is not None else 8192,
        "store": False,
    }
    try:
        response = lmstudio_chat.post_native_chat(
            native_base + "/api/v1/chat",
            payload=payload,
            headers=headers,
            timeout=90,
        )
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            "LM Studio Vision przekroczył 90 s dla jednego zdjęcia. "
            "Sprawdź obciążenie GPU/VRAM i log LM Studio; QA wysyła już obraz 768 px z reasoning=off."
        ) from exc
    except httpx.HTTPError as exc:
        detail = ""
        if getattr(exc, "response", None) is not None:
            try:
                detail = str(exc.response.text or "")[:500]
            except Exception:
                detail = ""
        raise RuntimeError(
            "LM Studio Vision odrzucił request do /api/v1/chat"
            + (f": {detail}" if detail else ".")
        ) from exc

    data = response.json()
    output = data.get("output") if isinstance(data, dict) else None
    if not isinstance(output, list):
        raise ValueError("LM Studio Vision zwrócił niepoprawny format odpowiedzi")
    raw = "".join(
        str(item.get("content") or "")
        for item in output
        if isinstance(item, dict) and item.get("type") == "message"
    ).strip()
    if not raw:
        raise ValueError("LM Studio Vision nie zwrócił treści odpowiedzi")
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Vision zwrócił niepoprawny format")
    if evaluation_context is not None:
        from . import visual_rubrics
        structured=visual_rubrics.validate(data.get('visual_evaluation'),evaluation_context,rubric)
        data.update(visual_evaluation=structured,composition_score=structured['artistic_coherence'],
                    aesthetic_score=structured['artistic_execution'],publishability_score=structured['communication_effectiveness'],
                    issues=structured['issues'])
    for key in ("composition_score", "aesthetic_score", "publishability_score"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError(f"Niepoprawna ocena modelu: {key}")
    for key in ("tags", "issues", "suggested_formats"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Niepoprawne pole modelu: {key}")
    if not isinstance(data.get("subject"), str):
        raise ValueError("Brak opisu zawartości zdjęcia")
    return data


def assess(asset, profile_description: str = "", use_vision: bool = True, *, evaluation_context=None, rubric=None) -> dict[str, Any]:
    if asset.media_type != "image":
        raise ValueError("AI Quality obsługuje na tym etapie zdjęcia, nie filmy")
    path = resolve_image(asset)
    try:
        current_tags=json.loads(asset.tags or "{}")
    except Exception:
        current_tags={}
    source_meta=current_tags.get("source_meta",{}) if isinstance(current_tags,dict) else {}
    try:
        technical = technical_quality(
            path,
            source_width=source_meta.get("width") if isinstance(source_meta,dict) else None,
            source_height=source_meta.get("height") if isinstance(source_meta,dict) else None,
        )
    except UnidentifiedImageError:
        if evaluation_context is None:raise
        from . import visual_rubrics
        return dict(asset_id=asset.id,technical={'readable':False},vision=None,overall_score=0.0,
                    visual_result=visual_rubrics.unreadable(),analysis_source='decoder_only',
                    assessment_provenance=dict(evaluator='deterministic_decoder',model_id='Pillow',model_version=PILLOW_VERSION))
    result: dict[str, Any] = {
        "asset_id": asset.id,
        "technical": technical,
        "vision": None,
        "analysis_source": "drive_thumbnail" if asset.source=="google_drive" else "local_original",
    }
    if use_vision:
        result["vision"] = vision_quality(path, profile_description, evaluation_context=evaluation_context, rubric=rubric) if evaluation_context is not None else vision_quality(path, profile_description)
        if evaluation_context is not None:
            from . import visual_rubrics
            result['visual_result']=result['vision'].pop('visual_evaluation')
            result['vision']['issues']=result['visual_result']['issues']
            result['overall_score']=visual_rubrics.compatibility_score(result['visual_result'],rubric)
        else:
            result["overall_score"] = round(
                technical["technical_score"] * 0.25
                + result["vision"]["composition_score"] * 0.20
                + result["vision"]["aesthetic_score"] * 0.20
                + result["vision"]["publishability_score"] * 0.35, 1
            )
    else:
        result["overall_score"] = None
    return result


def merge_quality_tags(asset, result: dict[str, Any]) -> str:
    try:
        current=json.loads(asset.tags or "{}")
    except Exception:
        current={}
    if not isinstance(current,dict):
        current={}
    values={key:value for key,value in result.items() if key not in {'visual_evaluation','cached'}}
    current.update({"quality_version":1,**values})
    if result.get('visual_evaluation'):
        row=result['visual_evaluation']
        asset.visual_rubric_id=row['rubric_id']
        current['visual_intelligence']={key:row[key] for key in ('id','fingerprint','rubric_id','rubric_version','evaluation_version')}
    return json.dumps(current,ensure_ascii=False)
