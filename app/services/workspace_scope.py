"""Workspace-scoped profile operations: the C1 tenant security boundary."""
from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    AdRecommendation, Asset, AuditEvent, ContentSession, EditorialSlot, PipelineJob,
    Campaign, Post, Profile, ProviderConnection, PublicationAttempt, ReviewOption, User,
    Workspace, WorkspaceMember, WorkspaceRole,
)
from .tenancy import TenantAccessDenied, TenantContext, VALID_ROLES

MUTATING_ROLES = {
    WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value,
    WorkspaceRole.MEMBER.value, WorkspaceRole.EDITOR.value,
}
ADMIN_ROLES = {WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value}


def require_role(context: TenantContext, allowed: Iterable[str]) -> None:
    if context.role not in set(allowed):
        raise TenantAccessDenied("This workspace role cannot perform the requested action")


def list_profiles(db: Session, context: TenantContext, *, active_only: bool = True) -> list[Profile]:
    stmt = select(Profile).where(Profile.workspace_id == context.workspace_id)
    if active_only:
        stmt = stmt.where(Profile.active.is_(True))
    return list(db.scalars(stmt.order_by(Profile.created_at)).all())


def get_profile(db: Session, context: TenantContext, profile_id: str) -> Profile | None:
    return db.scalar(select(Profile).where(
        Profile.id == profile_id, Profile.workspace_id == context.workspace_id,
    ))


def require_profile(db: Session, context: TenantContext, profile_id: str) -> Profile:
    profile = get_profile(db, context, profile_id)
    if not profile:
        raise TenantAccessDenied("Profile is outside the active workspace or does not exist")
    return profile


def get_post(db: Session, context: TenantContext, post_id: int) -> Post | None:
    return db.scalar(select(Post).join(Profile).where(
        Post.id == post_id, Profile.workspace_id == context.workspace_id,
    ))


def get_asset(db: Session, context: TenantContext, asset_id: int) -> Asset | None:
    return db.scalar(select(Asset).join(Profile).where(
        Asset.id == asset_id, Profile.workspace_id == context.workspace_id,
    ))


def record_audit(
    db: Session, context: TenantContext, *, action: str,
    entity_type: str, entity_id: str, detail: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        workspace_id=context.workspace_id, actor_user_id=context.user_id,
        action=action, entity_type=entity_type, entity_id=str(entity_id),
        detail_json=json.dumps(detail or {}, ensure_ascii=False, sort_keys=True),
    )
    db.add(event)
    return event


def create_profile(db: Session, context: TenantContext, **values) -> Profile:
    require_role(context, MUTATING_ROLES)
    profile_id = str(values["id"]).strip()
    if db.get(Profile, profile_id):
        raise ValueError("Profile id already exists")
    profile = Profile(workspace_id=context.workspace_id, **values)
    db.add(profile)
    record_audit(db, context, action="profile.created", entity_type="profile", entity_id=profile_id)
    db.commit()
    db.refresh(profile)
    return profile



def list_actor_workspaces(db: Session, context: TenantContext) -> list[Workspace]:
    return list(db.scalars(select(Workspace).join(WorkspaceMember).where(
        WorkspaceMember.user_id == context.user_id,
        WorkspaceMember.active.is_(True),
        Workspace.active.is_(True),
    ).order_by(Workspace.created_at)).all())


def create_workspace(db: Session, context: TenantContext, *, name: str) -> Workspace:
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Workspace name is required")
    workspace_id = f"workspace_{uuid.uuid4().hex[:12]}"
    slug_base = re.sub(r"[^a-z0-9]+", "-", cleaned.lower()).strip("-") or "workspace"
    slug = f"{slug_base[:90]}-{uuid.uuid4().hex[:8]}"
    workspace = Workspace(id=workspace_id, name=cleaned[:120], slug=slug, kind="customer")
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(
        workspace_id=workspace.id, user_id=context.user_id, role=WorkspaceRole.OWNER.value,
    ))
    new_context = TenantContext(
        user_id=context.user_id, workspace_id=workspace.id, role=WorkspaceRole.OWNER.value,
    )
    record_audit(
        db, new_context, action="workspace.created", entity_type="workspace",
        entity_id=workspace.id, detail={"source": "commercial_onboarding"},
    )
    db.commit()
    db.refresh(workspace)
    return workspace


def update_profile(db: Session, context: TenantContext, profile_id: str, **changes) -> Profile:
    require_role(context, MUTATING_ROLES)
    profile = require_profile(db, context, profile_id)
    allowed = {"name", "description", "media_folder", "tone_prompt", "active"}
    changed = {}
    for key, value in changes.items():
        if key in allowed and value is not None:
            setattr(profile, key, value)
            changed[key] = value
    record_audit(
        db, context, action="profile.updated", entity_type="profile",
        entity_id=profile_id, detail={"fields": sorted(changed)},
    )
    db.commit()
    db.refresh(profile)
    return profile


def add_member(db: Session, context: TenantContext, *, user_id: str, role: str) -> WorkspaceMember:
    require_role(context, ADMIN_ROLES)
    if role not in VALID_ROLES:
        raise ValueError("Invalid workspace role")
    if not db.get(User, user_id):
        raise ValueError("User does not exist")
    membership = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == context.workspace_id,
        WorkspaceMember.user_id == user_id,
    ))
    if membership:
        membership.role = role
        membership.active = True
    else:
        membership = WorkspaceMember(workspace_id=context.workspace_id, user_id=user_id, role=role)
        db.add(membership)
    record_audit(
        db, context, action="workspace.member_upserted", entity_type="workspace_member",
        entity_id=user_id, detail={"role": role},
    )
    db.commit()
    db.refresh(membership)
    return membership


def _owned_profile_id(db: Session, model, object_id: int) -> str | None:
    row = db.get(model, object_id)
    return str(row.profile_id) if row else None


def require_owned_profile_id(db: Session, context: TenantContext, profile_id: str | None) -> None:
    if not profile_id:
        raise TenantAccessDenied("Tenant-owned resource does not exist")
    require_profile(db, context, profile_id)


def require_post(db: Session, context: TenantContext, post_id: int) -> Post:
    row = get_post(db, context, post_id)
    if not row:
        raise TenantAccessDenied("Post is outside the active workspace or does not exist")
    return row


def require_asset(db: Session, context: TenantContext, asset_id: int) -> Asset:
    row = get_asset(db, context, asset_id)
    if not row:
        raise TenantAccessDenied("Asset is outside the active workspace or does not exist")
    return row


def require_session(db: Session, context: TenantContext, session_id: int) -> ContentSession:
    row = db.get(ContentSession, session_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_slot(db: Session, context: TenantContext, slot_id: int) -> EditorialSlot:
    row = db.get(EditorialSlot, slot_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_review_option(db: Session, context: TenantContext, option_id: int) -> ReviewOption:
    row = db.get(ReviewOption, option_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_job(db: Session, context: TenantContext, job_id: int) -> PipelineJob:
    row = db.get(PipelineJob, job_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_ad_recommendation(
    db: Session, context: TenantContext, recommendation_id: int,
) -> AdRecommendation:
    row = db.get(AdRecommendation, recommendation_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_publication_attempt(
    db: Session, context: TenantContext, attempt_id: int,
) -> PublicationAttempt:
    row = db.get(PublicationAttempt, attempt_id)
    require_owned_profile_id(db, context, row.profile_id if row else None)
    return row


def require_provider_connection(
    db: Session, context: TenantContext, connection_id: int,
) -> ProviderConnection:
    row = db.scalar(select(ProviderConnection).where(
        ProviderConnection.id == connection_id,
        ProviderConnection.workspace_id == context.workspace_id,
    ))
    if not row:
        raise TenantAccessDenied("Provider connection is outside the active workspace or does not exist")
    if row.profile_id:
        require_profile(db, context, row.profile_id)
    return row


def require_campaign(db: Session, context: TenantContext, campaign_id: int) -> Campaign:
    row = db.scalar(select(Campaign).where(
        Campaign.id == campaign_id, Campaign.workspace_id == context.workspace_id,
    ))
    if not row:
        raise TenantAccessDenied("Campaign is outside the active workspace or does not exist")
    require_profile(db, context, row.profile_id)
    return row


def validate_request_ownership(
    db: Session,
    context: TenantContext,
    *,
    path_params: dict,
    query_profile_id: str | None = None,
) -> None:
    """Central ownership guard for legacy routes that still load objects directly."""
    if "profile_id" in path_params:
        require_profile(db, context, str(path_params["profile_id"]))
    if query_profile_id:
        require_profile(db, context, query_profile_id)
    if "post_id" in path_params:
        require_post(db, context, int(path_params["post_id"]))
    if "asset_id" in path_params:
        require_asset(db, context, int(path_params["asset_id"]))
    if "session_id" in path_params:
        require_session(db, context, int(path_params["session_id"]))
    if "slot_id" in path_params:
        require_slot(db, context, int(path_params["slot_id"]))
    if "option_id" in path_params:
        require_review_option(db, context, int(path_params["option_id"]))
    if "job_id" in path_params:
        require_job(db, context, int(path_params["job_id"]))
    if "recommendation_id" in path_params:
        require_ad_recommendation(db, context, int(path_params["recommendation_id"]))
    if "attempt_id" in path_params:
        require_publication_attempt(db, context, int(path_params["attempt_id"]))
    if "connection_id" in path_params:
        require_provider_connection(db, context, int(path_params["connection_id"]))
    if "campaign_id" in path_params:
        require_campaign(db, context, int(path_params["campaign_id"]))


def profile_ids(db: Session, context: TenantContext, *, active_only: bool = False) -> list[str]:
    stmt = select(Profile.id).where(Profile.workspace_id == context.workspace_id)
    if active_only:
        stmt = stmt.where(Profile.active.is_(True))
    return list(db.scalars(stmt).all())


def require_admin(context: TenantContext) -> None:
    require_role(context, ADMIN_ROLES)
