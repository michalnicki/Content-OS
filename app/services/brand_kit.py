from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import BrandKit
from .tenancy import TenantContext
from . import workspace_scope


_PRESETS = {
    "food": {
        "primary_color": "#D86F45",
        "secondary_color": "#25201D",
        "accent_color": "#F1C75B",
        "heading_font": "Manrope",
        "body_font": "Inter",
        "brand_voice": "Apetyt, konkret, prosty język, nacisk na smak, teksturę i praktyczną wartość.",
    },
    "beauty": {
        "primary_color": "#DFA9B8",
        "secondary_color": "#241D22",
        "accent_color": "#F3D9A4",
        "heading_font": "DM Sans",
        "body_font": "Inter",
        "brand_voice": "Estetycznie, lekko, ekspercko, bez przesadnych obietnic.",
    },
    "tech": {
        "primary_color": "#7B8FF2",
        "secondary_color": "#171B22",
        "accent_color": "#A7E7D6",
        "heading_font": "Manrope",
        "body_font": "Inter",
        "brand_voice": "Konkretnie, nowocześnie, jasno tłumacząc korzyści i różnice.",
    },
    "default": {
        "primary_color": "#F2A07B",
        "secondary_color": "#1E252B",
        "accent_color": "#C9F27B",
        "heading_font": "Manrope",
        "body_font": "Inter",
        "brand_voice": "Naturalnie, konkretnie i spójnie z charakterem marki.",
    },
}


def _preset(category: str) -> dict:
    value=(category or "").strip().lower()
    for key in ("food","beauty","tech"):
        if key in value:
            return dict(_PRESETS[key])
    return dict(_PRESETS["default"])


def get(db: Session, context: TenantContext, profile_id: str) -> BrandKit | None:
    workspace_scope.require_profile(db, context, profile_id)
    return db.get(BrandKit, profile_id)


def serialize(row: BrandKit | None, profile_id: str) -> dict:
    if not row:
        return {
            "profile_id": profile_id,
            "category": "",
            "website_url": "",
            "tagline": "",
            "primary_color": "#F2A07B",
            "secondary_color": "#1E252B",
            "accent_color": "#C9F27B",
            "heading_font": "Manrope",
            "body_font": "Inter",
            "brand_voice": "",
            "logo_path": "",
            "source": "manual",
        }
    return {
        "profile_id": row.profile_id,
        "category": row.category,
        "website_url": row.website_url,
        "tagline": row.tagline,
        "primary_color": row.primary_color,
        "secondary_color": row.secondary_color,
        "accent_color": row.accent_color,
        "heading_font": row.heading_font,
        "body_font": row.body_font,
        "brand_voice": row.brand_voice,
        "logo_path": row.logo_path,
        "source": row.source,
    }


def suggest(*, category: str, name: str = "", description: str = "") -> dict:
    preset=_preset(category or description)
    tagline = ""
    if name:
        tagline = f"{name} · spójna marka, rozpoznawalny content"
    return {
        "profile_id": "",
        "category": category,
        "website_url": "",
        "tagline": tagline,
        **preset,
        "logo_path": "",
        "source": "suggested",
    }


def upsert(db: Session, context: TenantContext, profile_id: str, values: dict) -> BrandKit:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    workspace_scope.require_profile(db, context, profile_id)
    row=db.get(BrandKit, profile_id) or BrandKit(profile_id=profile_id)
    for key in (
        "category","website_url","tagline","primary_color","secondary_color","accent_color",
        "heading_font","body_font","brand_voice","logo_path","source"
    ):
        if key in values and values[key] is not None:
            setattr(row,key,values[key])
    db.add(row)
    workspace_scope.record_audit(
        db, context, action="brand_kit.updated", entity_type="profile",
        entity_id=profile_id, detail={"source": row.source, "category": row.category},
    )
    db.commit();db.refresh(row)
    return row
