"""Tenant-scoped ProviderConnection and one-time OAuth session lifecycle."""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import (
    OAuthSession, OAuthSessionStatus, ProviderCapability, ProviderConnection,
    ProviderConnectionStatus,
)
from ..providers import get_provider, supported_providers
from ..providers.base import OAuthCallbackContext, ProviderAdapterError
from . import workspace_scope
from .tenancy import TenantAccessDenied, TenantContext

CAPABILITIES = {item.value for item in ProviderCapability}
STATUSES = {item.value for item in ProviderConnectionStatus}
STATE_TTL_MINUTES = 10


class OAuthStateInvalid(ValueError):
    pass


class OAuthStateExpired(ValueError):
    pass


class OAuthStateReplayed(ValueError):
    pass


def _json_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, json.JSONDecodeError):
        return []
    return [str(item) for item in parsed if str(item) in CAPABILITIES]

def _raw_json_list(value: str) -> list[str]:
    try: parsed=json.loads(value or "[]")
    except (TypeError,json.JSONDecodeError): return []
    return [str(item) for item in parsed] if isinstance(parsed,list) else []


def _safe_metadata(value: str) -> dict:
    """Return only JSON metadata which cannot expose token/secret material."""
    try:
        parsed = json.loads(value or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    blocked=("token", "secret", "credential", "password", "api_key", "authorization")
    def clean(item):
        if isinstance(item, dict):
            return {str(k): clean(v) for k,v in item.items() if not any(x in str(k).lower() for x in blocked)}
        if isinstance(item, list): return [clean(v) for v in item]
        return item
    return clean(parsed) if isinstance(parsed, dict) else {}


def _normalize_capabilities(values) -> list[str]:
    result = sorted({str(value) for value in values})
    invalid = set(result) - CAPABILITIES
    if invalid or not result:
        raise ValueError(f"Invalid provider capabilities: {sorted(invalid)}")
    return result


def _state_digest(raw_state: str) -> str:
    if not raw_state:
        raise OAuthStateInvalid("OAuth state is missing")
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


def serialize(connection: ProviderConnection) -> dict:
    """Browser-safe representation. Secret-store references are intentionally omitted."""
    return {
        "id": connection.id,
        "profile_id": connection.profile_id,
        "provider": connection.provider,
        "connection_type": connection.connection_type,
        "status": connection.status,
        "external_account_id": connection.external_account_id,
        "external_account_label": connection.external_account_label,
        "capabilities": _json_list(connection.capabilities_json),
        "granted_scopes": _raw_json_list(connection.granted_scopes_json),
        "token_expires_at": connection.token_expires_at,
        "expires_at": connection.expires_at or connection.token_expires_at,
        "refresh_supported": bool(connection.refresh_supported),
        "connected_at": connection.connected_at,
        "disconnected_at": connection.disconnected_at,
        "last_error": connection.last_error,
        "health": connection.health,
        "health_checked_at": connection.health_checked_at,
        "last_verified_at": connection.last_verified_at,
        "metadata": _safe_metadata(connection.metadata_json),
    }


def list_connections(
    db: Session, context: TenantContext, *, profile_id: str | None = None,
) -> list[ProviderConnection]:
    stmt = select(ProviderConnection).where(
        ProviderConnection.workspace_id == context.workspace_id,
    )
    if profile_id:
        workspace_scope.require_profile(db, context, profile_id)
        stmt = stmt.where(ProviderConnection.profile_id == profile_id)
    return list(db.scalars(stmt.order_by(ProviderConnection.profile_id, ProviderConnection.provider)).all())


def get_connection(
    db: Session, context: TenantContext, connection_id: int,
) -> ProviderConnection | None:
    return db.scalar(select(ProviderConnection).where(
        ProviderConnection.id == connection_id,
        ProviderConnection.workspace_id == context.workspace_id,
    ))


def require_connection(
    db: Session, context: TenantContext, connection_id: int,
) -> ProviderConnection:
    connection = get_connection(db, context, connection_id)
    if not connection:
        raise TenantAccessDenied("Provider connection is outside the active workspace or does not exist")
    if connection.profile_id:
        workspace_scope.require_profile(db, context, connection.profile_id)
    return connection


def start_connect(
    db: Session,
    context: TenantContext,
    *,
    profile_id: str | None,
    provider: str,
    capabilities,
    connection_type: str = "social",
    connection: ProviderConnection | None = None,
    now: datetime | None = None,
) -> tuple[ProviderConnection, OAuthSession, str, str]:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    if profile_id:
        workspace_scope.require_profile(db, context, profile_id)
    adapter = get_provider(provider)
    grants = _normalize_capabilities(capabilities)
    now = now or datetime.utcnow()

    if connection is None:
        stmt=select(ProviderConnection).where(ProviderConnection.workspace_id == context.workspace_id, ProviderConnection.provider == provider, ProviderConnection.connection_type == connection_type)
        connection=db.scalar(stmt.where(ProviderConnection.profile_id == profile_id) if profile_id else stmt.where(ProviderConnection.profile_id.is_(None)))
    elif (
        connection.workspace_id != context.workspace_id
        or connection.profile_id != profile_id
        or connection.provider != provider
    ):
        raise TenantAccessDenied("Provider connection does not belong to the active tenant context")
    if connection is None:
        connection = ProviderConnection(
            workspace_id=context.workspace_id,
            profile_id=profile_id,
            provider=provider,
            connection_type=connection_type,
        )
        db.add(connection)
        db.flush()

    db.execute(update(OAuthSession).where(
        OAuthSession.connection_id == connection.id,
        OAuthSession.status == OAuthSessionStatus.PENDING.value,
    ).values(
        status=OAuthSessionStatus.ERROR.value,
        last_error="Superseded by a newer authorization attempt",
    ))
    raw_state = secrets.token_urlsafe(32)
    session = OAuthSession(
        id=uuid.uuid4().hex,
        state_digest=_state_digest(raw_state),
        actor_user_id=context.user_id,
        workspace_id=context.workspace_id,
        profile_id=profile_id,
        connection_id=connection.id,
        provider=provider,
        requested_capabilities_json=json.dumps(grants),
        status=OAuthSessionStatus.PENDING.value,
        expires_at=now + timedelta(minutes=STATE_TTL_MINUTES),
    )
    db.add(session)
    connection.status = ProviderConnectionStatus.CONNECTING.value
    connection.health = "pending"
    connection.last_error = ""
    connection.health_checked_at = now
    workspace_scope.record_audit(
        db, context, action="provider.connect_started",
        entity_type="provider_connection", entity_id=str(connection.id),
        detail={"provider": provider, "profile_id": profile_id, "capabilities": grants},
    )
    db.commit()
    db.refresh(connection)
    db.refresh(session)
    return connection, session, raw_state, adapter.authorization_url(state=raw_state)


def _pending_session(
    db: Session,
    context: TenantContext,
    *,
    raw_state: str,
    provider: str,
    claimed_workspace_id: str | None = None,
    claimed_profile_id: str | None = None,
    now: datetime | None = None,
) -> OAuthSession:
    now = now or datetime.utcnow()
    session = db.scalar(select(OAuthSession).where(
        OAuthSession.state_digest == _state_digest(raw_state),
        OAuthSession.provider == provider,
    ))
    if not session:
        raise OAuthStateInvalid("OAuth state is invalid")
    if session.actor_user_id != context.user_id or session.workspace_id != context.workspace_id:
        raise TenantAccessDenied("OAuth state does not belong to the current actor/workspace")
    if claimed_workspace_id and claimed_workspace_id != session.workspace_id:
        raise OAuthStateInvalid("OAuth callback workspace does not match the saved session")
    if claimed_profile_id and claimed_profile_id != session.profile_id:
        raise OAuthStateInvalid("OAuth callback profile does not match the saved session")
    if session.profile_id:
        workspace_scope.require_profile(db, context, session.profile_id)
    if session.status != OAuthSessionStatus.PENDING.value:
        raise OAuthStateReplayed("OAuth state has already been used")
    if session.expires_at <= now:
        session.status = OAuthSessionStatus.EXPIRED.value
        session.last_error = "OAuth state expired"
        db.commit()
        raise OAuthStateExpired("OAuth state has expired")
    return session



def callback_context_from_state(
    db: Session, *, raw_state: str, provider: str, expected_user_id: str,
) -> TenantContext:
    """Restore tenant context for an external OAuth redirect from the saved state.

    External providers cannot preserve Content OS custom workspace headers.
    The random one-time state is already bound to actor + workspace in OAuthSession.
    """
    digest=_state_digest(raw_state)
    session=db.scalar(select(OAuthSession).where(
        OAuthSession.state_digest==digest,
        OAuthSession.provider==provider,
    ))
    if not session:
        raise OAuthStateInvalid("OAuth state is invalid")
    if session.actor_user_id != expected_user_id:
        raise TenantAccessDenied("OAuth state does not belong to the current actor")
    from .tenancy import resolve_context
    return resolve_context(
        db,user_id=session.actor_user_id,workspace_id=session.workspace_id,
    )

def validate_authorization_state(
    db: Session, context: TenantContext, *, raw_state: str, provider: str,
) -> OAuthSession:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    return _pending_session(db, context, raw_state=raw_state, provider=provider)


def complete_callback(
    db: Session,
    context: TenantContext,
    *,
    provider: str,
    raw_state: str,
    code: str,
    provider_error: str = "",
    claimed_workspace_id: str | None = None,
    claimed_profile_id: str | None = None,
    now: datetime | None = None,
) -> ProviderConnection:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    now = now or datetime.utcnow()
    session = _pending_session(
        db, context, raw_state=raw_state, provider=provider,
        claimed_workspace_id=claimed_workspace_id,
        claimed_profile_id=claimed_profile_id, now=now,
    )
    consumed = db.execute(update(OAuthSession).where(
        OAuthSession.id == session.id,
        OAuthSession.status == OAuthSessionStatus.PENDING.value,
    ).values(status=OAuthSessionStatus.USED.value, used_at=now)).rowcount
    if consumed != 1:
        db.rollback()
        raise OAuthStateReplayed("OAuth state has already been used")

    stmt=select(ProviderConnection).where(
        ProviderConnection.id == session.connection_id,
        ProviderConnection.workspace_id == session.workspace_id,
        ProviderConnection.provider == session.provider,
    )
    connection=db.scalar(stmt.where(ProviderConnection.profile_id == session.profile_id) if session.profile_id else stmt.where(ProviderConnection.profile_id.is_(None)))
    if not connection:
        db.rollback()
        raise TenantAccessDenied("OAuth session connection is outside the saved tenant context")
    callback_context = OAuthCallbackContext(
        connection_id=connection.id,
        actor_user_id=session.actor_user_id,
        workspace_id=session.workspace_id,
        profile_id=session.profile_id,
        provider=session.provider,
        requested_capabilities=tuple(_json_list(session.requested_capabilities_json)),
    )
    try:
        result = get_provider(provider).validate_callback(
            context=callback_context, code=code, provider_error=provider_error,
        )
    except ProviderAdapterError as exc:
        session.status = OAuthSessionStatus.ERROR.value
        session.last_error = str(exc)
        connection.status = ProviderConnectionStatus.ERROR.value
        connection.health = "error"
        connection.last_error = str(exc)
        connection.health_checked_at = now
        workspace_scope.record_audit(
            db, context, action="provider.callback_failed",
            entity_type="provider_connection", entity_id=str(connection.id),
            detail={"provider": provider, "error": str(exc)},
        )
        db.commit()
        raise

    connection.status = result.status
    connection.external_account_id = result.external_account_id
    connection.external_account_label = result.external_account_label
    connection.capabilities_json = json.dumps(list(result.granted_capabilities))
    connection.granted_scopes_json = json.dumps(list(result.granted_scopes))
    connection.token_reference = result.token_reference
    connection.token_type = result.token_type
    connection.token_issued_at = result.token_issued_at
    connection.token_expires_at = result.token_expires_at
    connection.expires_at = result.token_expires_at
    connection.refresh_supported = result.refresh_supported
    connection.health = result.health
    connection.last_error = result.last_error
    connection.health_checked_at = now
    connection.last_verified_at = now
    connection.metadata_json = json.dumps({
        "provider": provider, "connection_type": connection.connection_type,
        "external_account_label": result.external_account_label,
    })
    if result.status == ProviderConnectionStatus.CONNECTED.value:
        connection.connected_at = now
        connection.disconnected_at = None
    else:
        connection.token_reference = ""
        connection.token_type = ""
    workspace_scope.record_audit(
        db, context, action="provider.callback_completed",
        entity_type="provider_connection", entity_id=str(connection.id),
        detail={"provider": provider, "status": result.status},
    )
    db.commit()
    db.refresh(connection)
    return connection


def disconnect(
    db: Session, context: TenantContext, connection_id: int, *, now: datetime | None = None,
) -> ProviderConnection:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    connection = require_connection(db, context, connection_id)
    get_provider(connection.provider).disconnect(token_reference=connection.token_reference)
    now = now or datetime.utcnow()
    connection.status = ProviderConnectionStatus.DISCONNECTED.value
    connection.capabilities_json = "[]"
    connection.granted_scopes_json = "[]"
    connection.token_reference = ""
    connection.token_type = ""
    connection.token_issued_at = None
    connection.token_expires_at = None
    connection.expires_at = None
    connection.refresh_supported = False
    connection.disconnected_at = now
    connection.health = "disconnected"
    connection.health_checked_at = now
    connection.last_verified_at = now
    connection.last_error = ""
    workspace_scope.record_audit(
        db, context, action="provider.disconnected",
        entity_type="provider_connection", entity_id=str(connection.id),
        detail={"provider": connection.provider, "profile_id": connection.profile_id},
    )
    db.commit()
    db.refresh(connection)
    return connection


def reconnect(
    db: Session,
    context: TenantContext,
    connection_id: int,
    *,
    capabilities=None,
) -> tuple[ProviderConnection, OAuthSession, str, str]:
    connection = require_connection(db, context, connection_id)
    requested = capabilities or _json_list(connection.capabilities_json) or ["analytics"]
    return start_connect(
        db, context, profile_id=connection.profile_id, provider=connection.provider,
        connection_type=connection.connection_type,
        capabilities=requested, connection=connection,
    )


def inspect_capabilities(db: Session, context: TenantContext, *, profile_id: str) -> dict:
    workspace_scope.require_profile(db, context, profile_id)
    rows = list_connections(db, context, profile_id=profile_id)
    return {
        "profile_id": profile_id,
        "available": sorted(CAPABILITIES),
        "providers": supported_providers(),
        "connections": [serialize(row) for row in rows],
    }


def list_resources(db: Session, context: TenantContext, connection_id: int) -> list[dict]:
    connection=require_connection(db,context,connection_id)
    if connection.status != ProviderConnectionStatus.CONNECTED.value:
        raise ValueError("Provider connection is not connected")
    rows=get_provider(connection.provider).list_resources(token_reference=connection.token_reference)
    return [{
        "id": row.id,
        "label": row.label,
        "resource_type": row.resource_type,
        "provider": row.provider,
        "metadata": row.metadata,
    } for row in rows]


def select_resource(
    db: Session, context: TenantContext, connection_id: int, *,
    resource_id: str, resource_type: str,
) -> ProviderConnection:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    connection=require_connection(db,context,connection_id)
    if connection.status != ProviderConnectionStatus.CONNECTED.value:
        raise ValueError("Provider connection is not connected")
    resource=get_provider(connection.provider).select_resource(
        token_reference=connection.token_reference,
        resource_id=resource_id,
        resource_type=resource_type,
    )
    connection.external_account_id=resource.id
    connection.external_account_label=resource.label
    try:
        metadata=json.loads(connection.metadata_json or "{}")
    except Exception:
        metadata={}
    metadata.update({
        "selected_resource_id":resource.id,
        "selected_resource_type":resource.resource_type,
        "selected_resource_label":resource.label,
        "resource_metadata":resource.metadata,
    })
    connection.metadata_json=json.dumps(metadata,ensure_ascii=False)
    connection.last_verified_at=datetime.utcnow()
    db.add(connection)
    workspace_scope.record_audit(
        db,context,action="provider.resource_selected",
        entity_type="provider_connection",entity_id=str(connection.id),
        detail={
            "provider":connection.provider,
            "resource_id":resource.id,
            "resource_type":resource.resource_type,
        },
    )
    db.commit();db.refresh(connection)
    return connection
