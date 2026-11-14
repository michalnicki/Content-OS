from __future__ import annotations

import json
import os
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import AdCreative, AssetEmbedding, AssetFingerprint, AssetVisualEvaluation, PostAsset, ReviewOption, SlotAsset
from . import comfy_engine, workspace_scope
from .tenancy import TenantContext


class AssetDeleteSourceForbidden(ValueError):
    pass


def _controlled_generated_roots() -> list[Path]:
    roots: list[Path] = []
    for raw in (
        str(comfy_engine.generated_dir()),
        os.getenv("COMFYUI_OUTPUT_DIR", "").strip(),
    ):
        if not raw:
            continue
        try:
            root = Path(raw).expanduser().resolve()
        except Exception:
            continue
        if root not in roots:
            roots.append(root)
    return roots


def _safe_generated_source_path(asset) -> Path:
    if str(asset.source or "").strip().lower() != "comfyui":
        raise AssetDeleteSourceForbidden("Tylko assety wygenerowane przez Content OS można usuwać z dysku.")
    try:
        path = Path(str(asset.path or "")).expanduser().resolve()
    except Exception as exc:
        raise AssetDeleteSourceForbidden("Nieprawidłowa ścieżka wygenerowanego assetu.") from exc
    for root in _controlled_generated_roots():
        try:
            path.relative_to(root)
            return path
        except ValueError:
            continue
    raise AssetDeleteSourceForbidden(
        "Plik nie znajduje się w kontrolowanym katalogu generacji Content OS / ComfyUI."
    )


class AssetDeleteBlocked(ValueError):
    def __init__(self, blockers: dict[str, int]):
        self.blockers = blockers
        super().__init__("Asset is still referenced by Content OS")


def delete_from_library(
    db: Session,
    context: TenantContext,
    asset_id: int,
    *,
    delete_source_file: bool = False,
) -> dict:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    asset = workspace_scope.require_asset(db, context, asset_id)

    blockers = {
        "posts": int(db.scalar(
            select(func.count()).select_from(PostAsset).where(PostAsset.asset_id == asset_id)
        ) or 0),
        "slots": 0,
        "review": 0,
        "ads": int(db.scalar(
            select(func.count()).select_from(AdCreative).where(AdCreative.asset_id == asset_id)
        ) or 0),
    }

    for payload in db.scalars(
        select(ReviewOption.asset_ids_json).where(ReviewOption.profile_id == asset.profile_id)
    ).all():
        try:
            ids = json.loads(payload or "[]")
        except (TypeError, ValueError):
            ids = []
        if asset_id in ids:
            blockers["review"] += 1

    if any(blockers.values()):
        raise AssetDeleteBlocked(blockers)

    filename = asset.filename
    source = asset.source
    profile_id = asset.profile_id

    source_deleted = False
    if delete_source_file:
        source_path = _safe_generated_source_path(asset)
        if source_path.exists():
            if not source_path.is_file():
                raise AssetDeleteSourceForbidden("Ścieżka assetu nie wskazuje na pojedynczy plik.")
            source_path.unlink()
            source_deleted = True

    db.execute(delete(SlotAsset).where(SlotAsset.asset_id == asset_id))
    db.execute(delete(AssetEmbedding).where(AssetEmbedding.asset_id == asset_id))
    db.execute(delete(AssetFingerprint).where(AssetFingerprint.asset_id == asset_id))
    db.execute(delete(AssetVisualEvaluation).where(AssetVisualEvaluation.asset_id == asset_id))
    workspace_scope.record_audit(
        db,
        context,
        action="asset.deleted_from_library",
        entity_type="asset",
        entity_id=str(asset_id),
        detail={
            "profile_id": profile_id,
            "filename": filename,
            "source": source,
            "source_file_deleted": source_deleted,
        },
    )
    db.delete(asset)
    db.commit()
    return {
        "deleted": asset_id,
        "filename": filename,
        "source_file_deleted": source_deleted,
    }
