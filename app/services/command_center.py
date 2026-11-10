"""Read-only, tenant-scoped V2 Command Center aggregation."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session

from ..models import (
    AdPerformanceSnapshot, AdRecommendation, BusinessEvent, Campaign, ContentSession,
    EditorialSlot, PerformanceSnapshot, PipelineJob, Post, Profile, ProfilePolicy,
    ProviderConnection, ProductionArtifact, ResearchSignal, ReviewOption,
)
from . import autonomy, campaigns, content_runs, identity_stills, provider_connections, system_health, profile_policy, workspace_scope
from .time_utils import local_now, utc_now
from .tenancy import TenantContext


def build(db: Session, context: TenantContext) -> dict:
    profiles = list(db.scalars(select(Profile).where(Profile.workspace_id == context.workspace_id).order_by(Profile.created_at)).all())
    profile_ids = [p.id for p in profiles]
    scope = profile_ids or ["__none__"]
    active_campaigns = list(db.scalars(select(Campaign).where(
        Campaign.workspace_id == context.workspace_id,
        Campaign.status.in_(["PLANNED", "ACTIVE"]),
    ).order_by(Campaign.updated_at.desc()).limit(20)).all())
    scheduled = db.scalar(select(func.count(Post.id)).where(
        Post.profile_id.in_(scope), Post.status == "SCHEDULED",
    )) or 0
    jobs = {
        "active": db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.profile_id.in_(scope), PipelineJob.status.in_(["PENDING", "RUNNING", "WAITING_EXTERNAL"]))) or 0,
        "failed": db.scalar(select(func.count(PipelineJob.id)).where(PipelineJob.profile_id.in_(scope), PipelineJob.status == "FAILED")) or 0,
    }
    sessions = db.scalar(select(func.count(ContentSession.id)).where(
        ContentSession.profile_id.in_(scope), ContentSession.parent_session_id.is_(None), ContentSession.status.in_(["NEW", "QUEUED", "RUNNING", "PLANNED"]),
    )) or 0
    connections = db.scalars(select(ProviderConnection).where(ProviderConnection.workspace_id == context.workspace_id, or_(ProviderConnection.profile_id.in_(scope), ProviderConnection.profile_id.is_(None))).order_by(ProviderConnection.updated_at.desc(), ProviderConnection.id).limit(100)).all()
    provider_items = [provider_connections.serialize(item) for item in connections]
    recommendations = db.scalar(select(func.count(AdRecommendation.id)).where(
        AdRecommendation.profile_id.in_(scope), AdRecommendation.status == "PENDING",
    )) or 0
    policy_rows = {
        row.profile_id: row for row in db.scalars(select(ProfilePolicy).where(ProfilePolicy.profile_id.in_(scope))).all()
    }
    profile_states = []
    for profile in profiles:
        policy = profile_policy.as_dict(policy_rows.get(profile.id))
        profile_states.append({
            "profile_id": profile.id, "autonomy_enabled": policy["autonomy_enabled"],
            "publishing_enabled": policy["publishing_enabled"], "analytics_enabled": policy["analytics_enabled"],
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
    operational = _operational(db, context, profiles, provider_items)
    return {
        "workspace": {"id": context.workspace_id, "profiles": [{"id": p.id, "name": p.name, "profile_type": p.profile_type, "active": p.active} for p in profiles]},
        "profile_states": profile_states,
        "campaigns": {"active": [campaigns.serialize(row) for row in active_campaigns], "active_count": db.scalar(select(func.count(Campaign.id)).where(Campaign.workspace_id == context.workspace_id, Campaign.status.in_(["PLANNED", "ACTIVE"]))) or 0},
        "review": operational["review"],
        "calendar": {"scheduled_posts": scheduled, **operational["calendar"]},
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
        "system_health": operational["system"]["state"],
        **{k: v for k, v in operational.items() if k not in {"review", "calendar"}},
    }


RUN_LIMIT = 20
ITEM_LIMIT = 12
ACTIVE_RUN_STATES = {"NEW", "QUEUED", "RUNNING", "STRATEGY_READY", "PLANNED"}
PRODUCTION_CLOSED = {"REVIEW", "REJECTED", "CANCELLED"}


def _confirmed_gaps(value):
    """Text output counters include not-yet-produced work; it is not an open failure."""
    if value.get("output_type") == "SOCIAL_POST_CANDIDATE":
        return value.get("gap_count", 0)
    if any(j["type"] == "ARTIFACT_PLAN" and j["status"] in {"DONE", "FAILED"} for j in value.get("jobs", [])) or value.get("status") in {"ERROR", "CANCELLED"}:
        return value.get("gap_count", 0)
    return 0


def _run(db, row):
    """Project the canonical descriptor, retaining frozen allocation, never allocating here."""
    value = content_runs.describe(db, row)
    keys = ("id", "brief", "target_profile_ids", "requested_count", "output_type", "status",
            "current_stage", "review_ready", "artifact_count", "gap_count", "created_at", "updated_at",
            "allocation", "calendar_warnings", "workload", "reuse_decisions")
    result = {key: value.get(key) for key in keys}
    if row.kind == "content_run_group":
        result["gap_count"] = value["coordination"]["unallocated_count"] + sum(
            _confirmed_gaps(item["progress"]) for item in value["per_profile"] if item.get("progress"))
    else:
        result["gap_count"] = _confirmed_gaps(value)
    result["produced"] = value.get("artifact_count", 0) + value.get("review_ready", 0)
    result["per_profile"] = []
    for item in value.get("per_profile", []):
        progress = item.get("progress") or (value if row.kind != "content_run_group" else item)
        result["per_profile"].append(dict(profile_id=item["profile_id"], allocated=item["allocated"],
            produced=progress.get("artifact_count", 0) + progress.get("review_ready", 0),
            review_ready=progress.get("review_ready", 0), gap_count=_confirmed_gaps(progress),
            status=progress.get("status"), current_stage=progress.get("current_stage"), workload=item.get("workload")))
    result["gaps"] = (value.get("gaps", []) + [dict(gap, profile_id=item["profile_id"])
        for item in value.get("per_profile", []) for gap in (item.get("progress") or {}).get("gaps", [])])[:20]
    result["reuse"] = dict(potential=len(value.get("reuse_opportunities", [])), executed=0, mode="PLANNING_ONLY")
    jobs = value.get("jobs", [])
    result["diagnostics"] = jobs[:240]  # Existing graph: at most 20 outputs across ten children.
    running = any(j["status"] == "RUNNING" for j in jobs)
    result["controls_blocked"] = "SYNCHRONOUS_STAGE_RUNNING" if running else None
    result["controls"] = [] if running or value["status"] == "CANCELLED" or all(j["status"] in {"DONE", "FAILED", "CANCELLED"} for j in jobs) else (
        ["resume", "cancel"] if value["status"] == "PAUSED" else ["pause", "cancel"])
    failed_ids = {j["id"] for j in jobs if j["status"] == "FAILED"}
    result["errors"] = [e for e in value.get("errors", []) if e.get("job_id") in failed_ids][:20]
    return result


def _operational(db, context, profiles, providers):
    scope = [p.id for p in profiles] or ["__none__"]
    root_filter = (ContentSession.profile_id.in_(scope), ContentSession.parent_session_id.is_(None),
                   ContentSession.kind.in_(["content_run", "content_run_group"]))
    roots = db.scalars(select(ContentSession).where(*root_filter).order_by(
        case((ContentSession.status.in_(ACTIVE_RUN_STATES), 0), else_=1),
        ContentSession.updated_at.desc(), ContentSession.id.desc()).limit(RUN_LIMIT)).all()
    runs = [_run(db, row) for row in roots]
    review_profiles = []
    calendar_profiles = []
    for profile in profiles:
        # Exactly the predicates used by the canonical Review feed; alternatives count once.
        slots = db.scalar(select(func.count(EditorialSlot.id)).where(
            EditorialSlot.profile_id == profile.id, EditorialSlot.status == "WAITING_FOR_HUMAN",
            exists().where(ReviewOption.slot_id == EditorialSlot.id, ReviewOption.status == "READY"))) or 0
        manual = db.scalar(select(func.count(Post.id)).where(Post.profile_id == profile.id,
            Post.status == "WAITING_FOR_HUMAN", Post.review_state == "IN_REVIEW",
            ~exists().where(EditorialSlot.post_id == Post.id))) or 0
        review_profiles.append(dict(profile_id=profile.id, waiting=slots + manual))
        policy = profile_policy.get(db, profile.id)
        now = local_now((policy.audience_timezone or policy.timezone) if policy else None)
        end = now + timedelta(days=14)
        counts = dict(db.execute(select(Post.status, func.count(Post.id)).where(
            Post.profile_id == profile.id, Post.review_state == "APPROVED",
            Post.status.in_(["APPROVED", "SCHEDULED"]), Post.publish_at >= now, Post.publish_at < end
        ).group_by(Post.status)).all())
        calendar_profiles.append(dict(profile_id=profile.id, approved=counts.get("APPROVED", 0),
            scheduled=counts.get("SCHEDULED", 0), total=sum(counts.values()), from_date=now, until_date=end))
    production_filter = (ProductionArtifact.workspace_id == context.workspace_id,
                         ProductionArtifact.profile_id.in_(scope), ProductionArtifact.status.notin_(PRODUCTION_CLOSED))
    production_counts = dict(db.execute(select(ProductionArtifact.status, func.count(ProductionArtifact.id))
                                       .where(*production_filter).group_by(ProductionArtifact.status)).all())
    artifacts = db.scalars(select(ProductionArtifact).where(*production_filter).order_by(
        case((ProductionArtifact.status == "BLOCKED", 0), else_=1),
        ProductionArtifact.updated_at.desc(), ProductionArtifact.id.desc()).limit(ITEM_LIMIT)).all()
    production_items = [dict(id=a.id, profile_id=a.profile_id, title=a.title, artifact_type=a.artifact_type,
                             status=a.status, blocker=a.blocker, updated_at=a.updated_at, generation=identity_stills.describe(db, a)["generation"]) for a in artifacts]
    # Existing dry-run path is read-only and uses the worker's exact scope/cooldown/coverage rule.
    replenishment = autonomy.ensure_replenishment(db, dry_run=True, workspace_id=context.workspace_id)
    by_profile = {v["profile_id"]: v for v in replenishment.get("profiles", [])}
    autonomy_profiles = []
    for profile in profiles:
        policy = profile_policy.as_dict(profile_policy.get(db, profile.id))
        row = by_profile.get(profile.id)
        reasons = []
        if not autonomy.enabled(): reasons.append("GLOBAL_DISABLED")
        if not profile.active: reasons.append("PROFILE_INACTIVE")
        if not policy["autonomy_enabled"]: reasons.append("POLICY_DISABLED")
        if autonomy.enabled() and not row: reasons.append("OUTSIDE_WORKER_SCOPE")
        if row and row["active"]: reasons.append("ACTIVE_CYCLE")
        if row and row["recent_cycle"]: reasons.append("COOLDOWN")
        if row and row["coverage_days"] >= replenishment["minimum_days"]: reasons.append("PLANNED_HORIZON_SUFFICIENT")
        autonomy_profiles.append(dict(profile_id=profile.id, autonomy_enabled=policy["autonomy_enabled"],
            publishing_enabled=policy["publishing_enabled"], replenishment_eligible=not reasons,
            reasons=reasons, worker_state=row))
    now = utc_now()
    signals = db.scalars(select(ResearchSignal).where(ResearchSignal.profile_id.in_(scope),
        ResearchSignal.observed_at >= now - timedelta(days=30)).order_by(
        ResearchSignal.observed_at.desc(), ResearchSignal.id.desc()).limit(ITEM_LIMIT)).all()
    health = system_health.build_health(db, workspace_id=context.workspace_id)  # DB/env/path checks only.
    runtime = health["runtime"]
    config = {k: runtime[k] for k in ("planner_model", "vision_model", "embedding_model", "scheduler_enabled")}
    config.update(comfy_workflow=runtime["comfy_workflow"]["exists"], comfy_output=runtime["comfy_output"]["exists"])
    blockers = []
    for run in runs:
        if run["status"] == "CANCELLED": continue
        if run["gap_count"]:
            blockers.append(dict(code="RUN_GAP", run_id=run["id"], profile_ids=run["target_profile_ids"],
                                 count=run["gap_count"], states=sorted({g["state"] for g in run["gaps"]}), action="command"))
        for error in run["errors"][:3]:
            blockers.append(dict(code="RUN_FAILED", run_id=run["id"], profile_ids=run["target_profile_ids"],
                                 reason=error.get("error") or error.get("detail"), action="settings"))
    for item in production_items:
        if item["blocker"] or (item["generation"] or {}).get("error") or item["status"] in {"TO_PRODUCE", "READY_FOR_APPROVAL", "MEDIA_RECEIVED", "BLOCKED"}:
            blockers.append(dict(code="PRODUCTION_WAIT", artifact_id=item["id"], profile_id=item["profile_id"],
                reason=item["blocker"] or (item["generation"] or {}).get("error"), state=item["status"], title=item["title"], action="content"))
    for item in providers:
        if item["status"] in {"error", "degraded", "expired", "reauth_required"}:
            blockers.append(dict(code="PROVIDER_ATTENTION", profile_id=item["profile_id"], provider=item["provider"],
                                 state=item["status"], reason=item["last_error"], action="settings"))
    for item in autonomy_profiles:
        if item['autonomy_enabled'] and not item['replenishment_eligible']:
            blockers.append(dict(code="AUTONOMY_WAIT", profile_id=item['profile_id'], reasons=item['reasons'], action="settings"))
    if runs and not config['planner_model']:
        blockers.append(dict(code="PLANNER_NOT_CONFIGURED", action="settings"))
    if not profiles: blockers.append(dict(code="PROFILE_REQUIRED", action="settings"))
    state = health['state']
    if state == 'ok' and any(b['code'] in {'RUN_GAP', 'RUN_FAILED', 'PROVIDER_ATTENTION', 'PLANNER_NOT_CONFIGURED'} for b in blockers):
        state = 'warning'
    return dict(
        can_mutate=context.role in workspace_scope.MUTATING_ROLES,
        content_runs=dict(items=runs, limit=RUN_LIMIT, total=db.scalar(select(func.count(ContentSession.id)).where(*root_filter)) or 0),
        review=dict(waiting=sum(p["waiting"] for p in review_profiles), profiles=review_profiles),
        production=dict(total=sum(production_counts.values()), by_status=production_counts, items=production_items, limit=ITEM_LIMIT),
        autonomy=dict(global_enabled=autonomy.enabled(), profiles=autonomy_profiles),
        calendar=dict(horizon_days=14, profiles=calendar_profiles, rule="APPROVED_POSTS_WITH_FUTURE_INTERNAL_DATE"),
        research=dict(items=[dict(id=s.id, profile_id=s.profile_id, topic=s.topic, source=s.source,
            observed_at=s.observed_at, valid_until=s.valid_until, confidence=s.confidence, score=s.score) for s in signals], limit=ITEM_LIMIT, window_days=30),
        # Strategy snapshots/Review feedback/raw performance are evidence, not validated durable learnings.
        learnings=dict(items=[], state="NO_PERSISTED_VALIDATED_LEARNINGS"),
        blockers=dict(items=blockers[:30], limited=len(blockers) > 30),
        system=dict(state=state, configuration=config, verification="CONFIGURATION_ONLY", publication_unknown=health["pipeline"]["publication_unknown"]),
        refreshed_at=now,
    )
