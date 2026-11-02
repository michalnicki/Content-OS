"""Read-only, tenant-scoped V2 Command Center aggregation."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AdRecommendation, Campaign, ContentSession, EditorialSlot, PipelineJob, Post, Profile, ProviderConnection
from . import campaigns, provider_connections, system_health
from .tenancy import TenantContext


def build(db: Session, context: TenantContext) -> dict:
    profiles = list(db.scalars(select(Profile).where(Profile.workspace_id == context.workspace_id).order_by(Profile.created_at)).all())
    profile_ids = [p.id for p in profiles]
    scope = profile_ids or ["__none__"]
    active_campaigns = list(db.scalars(select(Campaign).where(
        Campaign.workspace_id == context.workspace_id,
        Campaign.status.in_(["PLANNED", "ACTIVE"]),
    ).order_by(Campaign.updated_at.desc())).all())
    waiting = db.scalar(select(func.count(EditorialSlot.id)).where(
        EditorialSlot.profile_id.in_(scope), EditorialSlot.status == "WAITING_FOR_HUMAN",
    )) or 0
    scheduled = db.scalar(select(func.count(Post.id)).where(
        Post.profile_id.in_(scope), Post.status == "SCHEDULED",
    )) or 0
    jobs = {
        "active": db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.profile_id.in_(scope), PipelineJob.status.in_(["PENDING", "RUNNING", "WAITING_EXTERNAL"]))) or 0,
        "failed": db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.profile_id.in_(scope), PipelineJob.status == "FAILED")) or 0,
    }
    sessions = db.scalar(select(func.count(ContentSession.id)).where(
        ContentSession.profile_id.in_(scope), ContentSession.status.in_(["NEW", "QUEUED", "RUNNING", "PLANNED"]),
    )) or 0
    connections = provider_connections.list_connections(db, context)
    provider_items = [provider_connections.serialize(item) for item in connections]
    recommendations = db.scalar(select(func.count(AdRecommendation.id)).where(
        AdRecommendation.profile_id.in_(scope), AdRecommendation.status == "PENDING",
    )) or 0
    blockers = []
    if not profiles:
        blockers.append({"key": "profile_required", "detail": "Create a profile before starting content work."})
    if not connections:
        blockers.append({"key": "provider_not_connected", "detail": "No provider connection is configured."})
    for item in provider_items:
        if item["status"] in {"error", "reauth_required", "expired", "degraded"}:
            blockers.append({"key": "provider_" + item["status"], "connection_id": item["id"], "detail": item["last_error"] or "Provider connection needs attention."})
    return {
        "workspace": {"id": context.workspace_id, "profiles": [{"id": p.id, "name": p.name, "profile_type": p.profile_type} for p in profiles]},
        "campaigns": {"active": [campaigns.serialize(row) for row in active_campaigns], "active_count": len(active_campaigns)},
        "review": {"waiting": waiting},
        "calendar": {"scheduled_posts": scheduled},
        "pipeline": {**jobs, "active_sessions": sessions},
        "provider_connections": provider_items,
        "ads": {"pending_recommendations": recommendations},
        "analytics": {"available": False, "detail": "No workspace-level analytics aggregation is available yet."},
        "readiness": {"ready": not blockers, "blockers": blockers},
        "system_health": system_health.build_health(db, workspace_id=context.workspace_id)["state"],
    }
