"""Tenant-scoped Campaign operations for the additive Backend V2 foundation."""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AdRecommendation, Campaign, ContentSession, EditorialSlot, Post
from . import workspace_scope
from .tenancy import TenantAccessDenied, TenantContext

STATUSES = {"DRAFT", "PLANNED", "ACTIVE", "PAUSED", "COMPLETED", "ARCHIVED"}


def _json(value: str, fallback):
    try:
        parsed = json.loads(value or "")
    except (TypeError, json.JSONDecodeError):
        return fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def serialize(row: Campaign) -> dict:
    return {
        "id": row.id, "workspace_id": row.workspace_id, "profile_id": row.profile_id,
        "name": row.name, "description": row.description, "brief": row.brief,
        "objective": row.objective, "status": row.status, "start_at": row.start_at,
        "end_at": row.end_at, "operator_timezone": row.operator_timezone,
        "audience_timezone": row.audience_timezone,
        "target_platforms": _json(row.target_platforms_json, []),
        "campaign_type": row.campaign_type, "kpi_targets": _json(row.kpi_targets_json, {}),
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def list_campaigns(db: Session, context: TenantContext, *, profile_id: str | None = None) -> list[Campaign]:
    stmt = select(Campaign).where(Campaign.workspace_id == context.workspace_id)
    if profile_id:
        workspace_scope.require_profile(db, context, profile_id)
        stmt = stmt.where(Campaign.profile_id == profile_id)
    return list(db.scalars(stmt.order_by(Campaign.updated_at.desc(), Campaign.id.desc())).all())


def get_campaign(db: Session, context: TenantContext, campaign_id: int) -> Campaign | None:
    return db.scalar(select(Campaign).where(
        Campaign.id == campaign_id, Campaign.workspace_id == context.workspace_id,
    ))


def require_campaign(db: Session, context: TenantContext, campaign_id: int) -> Campaign:
    row = get_campaign(db, context, campaign_id)
    if not row:
        raise TenantAccessDenied("Campaign is outside the active workspace or does not exist")
    workspace_scope.require_profile(db, context, row.profile_id)
    return row


def create_campaign(db: Session, context: TenantContext, **values) -> Campaign:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    profile_id = values["profile_id"]
    workspace_scope.require_profile(db, context, profile_id)
    status = values.get("status", "DRAFT")
    if status not in STATUSES:
        raise ValueError("Invalid campaign status")
    name=values["name"].strip()
    if not name: raise ValueError("Campaign name cannot be blank")
    if values.get("start_at") and values.get("end_at") and values["end_at"] < values["start_at"]: raise ValueError("Campaign end_at cannot precede start_at")
    row = Campaign(
        workspace_id=context.workspace_id, profile_id=profile_id,
        name=name, description=values.get("description", ""),
        brief=values.get("brief", ""), objective=values.get("objective", "awareness"),
        status=status, start_at=values.get("start_at"), end_at=values.get("end_at"),
        operator_timezone=values.get("operator_timezone", "Europe/Warsaw"),
        audience_timezone=values.get("audience_timezone", "Europe/Warsaw"),
        target_platforms_json=json.dumps(values.get("target_platforms", [])),
        campaign_type=values.get("campaign_type", "content"),
        kpi_targets_json=json.dumps(values.get("kpi_targets", {})),
    )
    db.add(row)
    db.flush()
    workspace_scope.record_audit(db, context, action="campaign.created", entity_type="campaign", entity_id=str(row.id))
    db.commit(); db.refresh(row)
    return row


def update_campaign(db: Session, context: TenantContext, campaign_id: int, **changes) -> Campaign:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row = require_campaign(db, context, campaign_id)
    if changes.get("profile_id") is not None:
        raise ValueError("Campaign profile_id is immutable")
    start=changes.get("start_at", row.start_at); end=changes.get("end_at", row.end_at)
    if start and end and end < start: raise ValueError("Campaign end_at cannot precede start_at")
    for key in ("name", "description", "brief", "objective", "start_at", "end_at", "operator_timezone", "audience_timezone", "campaign_type"):
        if key in changes and changes[key] is not None:
            if key == "name" and not changes[key].strip(): raise ValueError("Campaign name cannot be blank")
            setattr(row, key, changes[key])
    if changes.get("status") is not None:
        if changes["status"] not in STATUSES:
            raise ValueError("Invalid campaign status")
        row.status = changes["status"]
    if changes.get("target_platforms") is not None:
        row.target_platforms_json = json.dumps(changes["target_platforms"])
    if changes.get("kpi_targets") is not None:
        row.kpi_targets_json = json.dumps(changes["kpi_targets"])
    workspace_scope.record_audit(db, context, action="campaign.updated", entity_type="campaign", entity_id=str(row.id))
    db.commit(); db.refresh(row)
    return row


def summary(db: Session, context: TenantContext, campaign_id: int) -> dict:
    row = require_campaign(db, context, campaign_id)
    def count(model, *conditions):
        return db.scalar(select(func.count(model.id)).where(*conditions)) or 0
    posts = count(Post, Post.campaign_id == row.id, Post.profile_id == row.profile_id)
    slots = count(EditorialSlot, EditorialSlot.campaign_id == row.id, EditorialSlot.profile_id == row.profile_id)
    sessions = count(ContentSession, ContentSession.campaign_id == row.id, ContentSession.profile_id == row.profile_id)
    review_waiting = count(EditorialSlot, EditorialSlot.campaign_id == row.id, EditorialSlot.profile_id == row.profile_id, EditorialSlot.status == "WAITING_FOR_HUMAN")
    scheduled = count(Post, Post.campaign_id == row.id, Post.profile_id == row.profile_id, Post.status == "SCHEDULED")
    recommendations = count(AdRecommendation, AdRecommendation.campaign_id == row.id, AdRecommendation.profile_id == row.profile_id)
    return {"campaign": serialize(row), "counts": {
        "posts": posts, "editorial_slots": slots, "content_sessions": sessions,
        "waiting_for_review": review_waiting, "scheduled_posts": scheduled,
        "ads_recommendations": recommendations,
    }}
