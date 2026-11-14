"""Deterministic tenant bootstrap and fake identity for local, CI and preview use."""
from __future__ import annotations

import os
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User, Workspace, WorkspaceMember, WorkspaceRole

DEFAULT_USER_ID = "default_user"
DEFAULT_WORKSPACE_ID = "default_workspace"
PREVIEW_USER_ID = "preview_user"
PREVIEW_WORKSPACE_ID = "preview_workspace"
VALID_ROLES = {role.value for role in WorkspaceRole}


@dataclass(frozen=True)
class TenantContext:
    user_id: str
    workspace_id: str
    role: str


class TenantAccessDenied(Exception):
    pass


def _ensure_identity(
    db: Session, *, user_id: str, email: str, display_name: str,
    workspace_id: str, workspace_name: str, slug: str, kind: str,
) -> TenantContext:
    user = db.get(User, user_id)
    if not user:
        user = User(id=user_id, email=email, display_name=display_name)
        db.add(user)
    workspace = db.get(Workspace, workspace_id)
    if not workspace:
        workspace = Workspace(id=workspace_id, name=workspace_name, slug=slug, kind=kind)
        db.add(workspace)
    db.flush()
    member = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user_id,
    ))
    if not member:
        member = WorkspaceMember(
            workspace_id=workspace_id, user_id=user_id, role=WorkspaceRole.OWNER.value,
        )
        db.add(member)
    db.flush()
    return TenantContext(user_id=user_id, workspace_id=workspace_id, role=member.role)


def ensure_default_tenant(db: Session) -> TenantContext:
    return _ensure_identity(
        db, user_id=DEFAULT_USER_ID, email="local-user@content-os.invalid",
        display_name="Local Content OS User", workspace_id=DEFAULT_WORKSPACE_ID,
        workspace_name="Default Workspace", slug="default-workspace", kind="default",
    )


def ensure_preview_tenant(db: Session) -> TenantContext:
    return _ensure_identity(
        db, user_id=PREVIEW_USER_ID, email="preview-user@content-os.invalid",
        display_name="Render Preview User", workspace_id=PREVIEW_WORKSPACE_ID,
        workspace_name="Preview Workspace", slug="preview-workspace", kind="preview",
    )


def configured_fake_identity() -> tuple[str, str]:
    preview_enabled = os.getenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", "").strip().lower() in {"1", "true", "yes"}
    default_user = PREVIEW_USER_ID if preview_enabled else DEFAULT_USER_ID
    default_workspace = PREVIEW_WORKSPACE_ID if preview_enabled else DEFAULT_WORKSPACE_ID
    return (
        os.getenv("CONTENT_OS_FAKE_USER_ID", default_user).strip() or default_user,
        os.getenv("CONTENT_OS_FAKE_WORKSPACE_ID", default_workspace).strip() or default_workspace,
    )


def resolve_context(db: Session, *, user_id: str, workspace_id: str) -> TenantContext:
    membership = db.scalar(select(WorkspaceMember).join(User).join(Workspace).where(
        WorkspaceMember.user_id == user_id,
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.active.is_(True),
        User.active.is_(True),
        Workspace.active.is_(True),
    ))
    if not membership:
        raise TenantAccessDenied("The actor is not an active member of this workspace")
    if membership.role not in VALID_ROLES:
        raise TenantAccessDenied("The workspace membership role is invalid")
    return TenantContext(user_id=user_id, workspace_id=workspace_id, role=membership.role)
