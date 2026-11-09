from __future__ import annotations

import json

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import AdCreative, AssetEmbedding, AssetFingerprint, PostAsset, ReviewOption, SlotAsset
from . import workspace_scope
from .tenancy import TenantContext


class AssetDeleteBlocked(ValueError):
    def __init__(self, blockers: dict[str, int]):
        self.blockers = blockers
        super().__init__("Asset is still referenced by Content OS")


def delete_from_library(
    db: Session,
    context: TenantContext,
    asset_id: int,
) -> dict:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    asset = workspace_scope.require_asset(db, context, asset_id)

    blockers = {
        "posts": int(db.scalar(
            select(func.count()).select_from(PostAsset).where(PostAsset.asset_id == asset_id)
        ) or 0),
        "slots": int(db.scalar(
            select(func.count()).select_from(SlotAsset).where(SlotAsset.asset_id == asset_id)
        ) or 0),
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

    db.execute(delete(AssetEmbedding).where(AssetEmbedding.asset_id == asset_id))
    db.execute(delete(AssetFingerprint).where(AssetFingerprint.asset_id == asset_id))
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
            "source_file_deleted": False,
        },
    )
    db.delete(asset)
    db.commit()
    return {
        "deleted": asset_id,
        "filename": filename,
        "source_file_deleted": False,
    }
