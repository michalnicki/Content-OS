"""Read-only, tenant-scoped V2 Command Center aggregation."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    AdPerformanceSnapshot, AdRecommendation, BusinessEvent, Campaign, ContentSession,
    EditorialSlot, PerformanceSnapshot, PipelineJob, Post, Profile, ProfilePolicy,
    ProviderConnection,
)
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
    policy_rows = {
        row.profile_id: row for row in db.scalars(select(ProfilePolicy).where(ProfilePolicy.profile_id.in_(scope))).all()
    }
    profile_states = []
    for profile in profiles:
        policy = policy_rows.get(profile.id)
        profile_states.append({
            "profile_id": profile.id, "autonomy_enabled": bool(policy and policy.autonomy_enabled),
            "publishing_enabled": bool(policy and policy.publishing_enabled),
            "analytics_enabled": bool(policy and policy.analytics_enabled),
        })
    organic_count = db.scalar(select(func.count(PerformanceSnapshot.id)).where(PerformanceSnapshot.profile_id.in_(scope))) or 0
    business_count = db.scalar(select(func.count(BusinessEvent.id)).where(BusinessEvent.profile_id.in_(scope))) or 0
    paid_count = db.scalar(select(func.count(AdPerformanceSnapshot.id)).where(AdPerformanceSnapshot.profile_id.in_(scope))) or 0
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
        "profile_states": profile_states,
        "campaigns": {"active": [campaigns.serialize(row) for row in active_campaigns], "active_count": len(active_campaigns)},
        "review": {"waiting": waiting},
        "calendar": {"scheduled_posts": scheduled},
        "pipeline": {**jobs, "active_sessions": sessions},
        "provider_connections": provider_items,
        "ads": {"pending_recommendations": recommendations},
        "analytics": {
            "available": bool(organic_count or business_count or paid_count),
            "organic_performance": {"available": bool(organic_count), "records": organic_count},
            "business_revenue": {"available": bool(business_count), "records": business_count},
            "paid_performance": {"available": bool(paid_count), "records": paid_count},
        },
        "readiness": {"ready": not blockers, "blockers": blockers},
        "system_health": system_health.build_health(db, workspace_id=context.workspace_id)["state"],
    }
