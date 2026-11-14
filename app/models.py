from __future__ import annotations
from datetime import datetime
from enum import Enum
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class PipelineStatus(str, Enum):
    NEW = "NEW"
    AI_REVIEWED = "AI_REVIEWED"
    WAITING_FOR_HUMAN = "WAITING_FOR_HUMAN"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SCHEDULED = "SCHEDULED"
    PUBLISHING = "PUBLISHING"
    PUBLISH_UNKNOWN = "PUBLISH_UNKNOWN"
    PUBLISHED = "PUBLISHED"
    ANALYZED = "ANALYZED"
    ERROR = "ERROR"

class WorkspaceRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    REVIEWER = "reviewer"
    EDITOR = "editor"
    VIEWER = "viewer"

class ProviderCapability(str, Enum):
    ANALYTICS = "analytics"
    PUBLISH = "publish"
    ADS_READ = "ads_read"
    ADS_WRITE = "ads_write"

class ProviderConnectionStatus(str, Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"
    REAUTH_REQUIRED = "reauth_required"
    DEGRADED = "degraded"
    EXPIRED = "expired"

class OAuthSessionStatus(str, Enum):
    PENDING = "pending"
    USED = "used"
    EXPIRED = "expired"
    ERROR = "error"

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    memberships: Mapped[list[WorkspaceMember]] = relationship(back_populates="user", cascade="all, delete-orphan")

class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="customer", index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    memberships: Mapped[list[WorkspaceMember]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    profiles: Mapped[list[Profile]] = relationship(back_populates="workspace")
    campaigns: Mapped[list[Campaign]] = relationship(back_populates="workspace", cascade="all, delete-orphan")

class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=WorkspaceRole.MEMBER.value)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    workspace: Mapped[Workspace] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")

class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False, index=True, default="default_workspace",
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    profile_type: Mapped[str] = mapped_column(String(64), default="brand")
    description: Mapped[str] = mapped_column(Text, default="")
    tone_prompt: Mapped[str] = mapped_column(Text, default="")
    media_folder: Mapped[str] = mapped_column(String(500), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    workspace: Mapped[Workspace] = relationship(back_populates="profiles")
    assets: Mapped[list[Asset]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    posts: Mapped[list[Post]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    provider_connections: Mapped[list[ProviderConnection]] = relationship(back_populates="profile", cascade="all, delete-orphan")

class BrandKit(Base):
    __tablename__ = "brand_kits"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    category: Mapped[str] = mapped_column(String(80), default="")
    website_url: Mapped[str] = mapped_column(String(500), default="")
    tagline: Mapped[str] = mapped_column(String(250), default="")
    primary_color: Mapped[str] = mapped_column(String(16), default="#F2A07B")
    secondary_color: Mapped[str] = mapped_column(String(16), default="#1E252B")
    accent_color: Mapped[str] = mapped_column(String(16), default="#C9F27B")
    heading_font: Mapped[str] = mapped_column(String(120), default="Manrope")
    body_font: Mapped[str] = mapped_column(String(120), default="Inter")
    brand_voice: Mapped[str] = mapped_column(Text, default="")
    visual_direction: Mapped[str] = mapped_column(Text, default="")
    content_pillars_json: Mapped[str] = mapped_column(Text, default="[]")
    target_audience: Mapped[str] = mapped_column(Text, default="")
    reference_asset_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    logo_path: Mapped[str] = mapped_column(String(1000), default="")
    source: Mapped[str] = mapped_column(String(32), default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ProviderConnection(Base):
    __tablename__ = "provider_connections"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "profile_id", "provider", "connection_type", "external_account_id",
            name="uq_provider_connection_scope_identity",
        ),
        # SQLite/PostgreSQL UNIQUE constraints treat NULL values as distinct.
        # Workspace-scoped connections have profile_id=NULL, so enforce their
        # identity with a dedicated partial unique index as well.
        Index(
            "uq_provider_connection_workspace_identity",
            "workspace_id", "provider", "connection_type", "external_account_id",
            unique=True,
            sqlite_where=text("profile_id IS NULL"),
            postgresql_where=text("profile_id IS NULL"),
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    connection_type: Mapped[str] = mapped_column(String(64), default="social")
    status: Mapped[str] = mapped_column(String(32), default=ProviderConnectionStatus.DISCONNECTED.value, nullable=False, index=True)
    external_account_id: Mapped[str] = mapped_column(String(250), default="")
    external_account_label: Mapped[str] = mapped_column(String(250), default="")
    capabilities_json: Mapped[str] = mapped_column(Text, default="[]")
    granted_scopes_json: Mapped[str] = mapped_column(Text, default="[]")
    token_reference: Mapped[str] = mapped_column(String(500), default="")
    token_type: Mapped[str] = mapped_column(String(64), default="")
    token_issued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    refresh_supported: Mapped[bool] = mapped_column(Boolean, default=False)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    health: Mapped[str] = mapped_column(String(32), default="unknown")
    health_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    profile: Mapped[Profile] = relationship(back_populates="provider_connections")
    oauth_sessions: Mapped[list[OAuthSession]] = relationship(back_populates="connection", cascade="all, delete-orphan")


class Campaign(Base):
    """Business/workflow container which links existing pipeline work incrementally."""
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    brief: Mapped[str] = mapped_column(Text, default="")
    objective: Mapped[str] = mapped_column(String(100), default="awareness")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    operator_timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    audience_timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    target_platforms_json: Mapped[str] = mapped_column(Text, default="[]")
    campaign_type: Mapped[str] = mapped_column(String(64), default="content")
    kpi_targets_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    workspace: Mapped[Workspace] = relationship(back_populates="campaigns")

class OAuthSession(Base):
    __tablename__ = "oauth_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True, index=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_capabilities_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default=OAuthSessionStatus.PENDING.value, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    connection: Mapped[ProviderConnection] = relationship(back_populates="oauth_sessions")

class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("profile_id", "content_hash", name="uq_profile_hash"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(64), default="local_folder")
    path: Mapped[str] = mapped_column(String(1000), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    media_type: Mapped[str] = mapped_column(String(32), default="image")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=PipelineStatus.NEW.value, index=True)
    ai_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_rubric_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tags: Mapped[str] = mapped_column(Text, default="[]")
    index_status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    index_attempts: Mapped[int] = mapped_column(Integer, default=0)
    index_error: Mapped[str] = mapped_column(Text, default="")
    index_not_before: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    profile: Mapped[Profile] = relationship(back_populates="assets")
    post_links: Mapped[list[PostAsset]] = relationship(back_populates="asset", cascade="all, delete-orphan")

class VisualRubric(Base):
    __tablename__ = "visual_rubrics"
    rubric_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    definition_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    definition_json: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AssetVisualEvaluation(Base):
    __tablename__ = "asset_visual_evaluations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "asset_id", "fingerprint", name="uq_asset_visual_evaluation"),
        ForeignKeyConstraint(["rubric_id", "rubric_version"], ["visual_rubrics.rubric_id", "visual_rubrics.version"]),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    asset_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_version: Mapped[int] = mapped_column(Integer, nullable=False)
    evaluation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    context_json: Mapped[str] = mapped_column(Text, nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    compatibility_json: Mapped[str] = mapped_column(Text, nullable=False)
    compatibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    provenance_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(250), default="")
    format: Mapped[str] = mapped_column(String(32), default="photo")
    category: Mapped[str] = mapped_column(String(64), default="")
    content_tier: Mapped[str] = mapped_column(String(32), default="STANDARD", index=True)
    caption: Mapped[str] = mapped_column(Text, default="")
    platforms: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default=PipelineStatus.WAITING_FOR_HUMAN.value, index=True)
    review_state: Mapped[str] = mapped_column(String(32), default="IN_REVIEW", server_default="IN_REVIEW")
    distributions: Mapped[list[PostDistribution]] = relationship(cascade="all, delete-orphan")
    publish_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(250), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    profile: Mapped[Profile] = relationship(back_populates="posts")
    asset_links: Mapped[list[PostAsset]] = relationship(back_populates="post", cascade="all, delete-orphan", order_by="PostAsset.position")

class PostAsset(Base):
    __tablename__ = "post_assets"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    post: Mapped[Post] = relationship(back_populates="asset_links")
    asset: Mapped[Asset] = relationship(back_populates="post_links")


class AdvisorThread(Base):
    __tablename__ = "advisor_threads"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), default="chat", nullable=False, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    advisor_thread_id: Mapped[str | None] = mapped_column(ForeignKey("advisor_threads.id", ondelete="SET NULL"), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(100), default="")
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class ContentSession(Base):
    __tablename__ = "content_sessions"
    __table_args__ = (UniqueConstraint("profile_id", "request_key", name="uq_session_request"),)
    request_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    request_workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True)
    parent_session_id: Mapped[int | None] = mapped_column(ForeignKey("content_sessions.id"), nullable=True, index=True)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(64), default="editorial_cycle", index=True)
    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)
    goal: Mapped[str] = mapped_column(Text, default="")
    plan_json: Mapped[str] = mapped_column(Text, default="{}")
    context_json: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ProfileRelationship(Base):
    __tablename__ = 'profile_relationships'
    __table_args__ = (UniqueConstraint('workspace_id','source_profile_id','target_profile_id',name='uq_profile_relationship'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey('workspaces.id'), index=True)
    source_profile_id: Mapped[str] = mapped_column(ForeignKey('profiles.id'))
    target_profile_id: Mapped[str] = mapped_column(ForeignKey('profiles.id'))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    calendar_context_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    overlap: Mapped[str] = mapped_column(String(16), default='NONE')
    reuse_modes_json: Mapped[str] = mapped_column(Text, default='[]')
    allowed_topics_json: Mapped[str] = mapped_column(Text, default='[]')
    blocked_topics_json: Mapped[str] = mapped_column(Text, default='[]')
    native_collaboration: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default='')
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


Index('uq_session_workspace_request', ContentSession.request_workspace_id, ContentSession.request_key, unique=True)
Index('uq_session_parent_profile', ContentSession.parent_session_id, ContentSession.profile_id, unique=True)


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"
    __table_args__ = (UniqueConstraint("session_id", "job_key", name="uq_session_job_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("content_sessions.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    job_key: Mapped[str] = mapped_column(String(120), nullable=False)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=100, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    not_before: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResearchSignal(Base):
    __tablename__ = "research_signals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    signal_type: Mapped[str] = mapped_column(String(64), default="trend", index=True)
    topic: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(1500), default="")
    region: Mapped[str] = mapped_column(String(64), default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    raw_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PerformanceSnapshot(Base):
    __tablename__ = "performance_snapshots"
    __table_args__ = (UniqueConstraint("profile_id", "platform", "external_content_id", "captured_at", name="uq_metric_snapshot"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_content_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"), nullable=True, index=True)
    theme: Mapped[str] = mapped_column(String(120), default="", index=True)
    format: Mapped[str] = mapped_column(String(32), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    saves: Mapped[int | None] = mapped_column(Integer, nullable=True)
    follows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_json: Mapped[str] = mapped_column(Text, default="{}")


class EditorialSlot(Base):
    __tablename__ = "editorial_slots"
    scheduling_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    __table_args__ = (UniqueConstraint("session_id", "slot_key", name="uq_session_slot_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("content_sessions.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    slot_key: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PLANNED", index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    theme: Mapped[str] = mapped_column(String(250), default="", index=True)
    lane: Mapped[str] = mapped_column(String(32), default="experiment", index=True)
    format: Mapped[str] = mapped_column(String(32), default="photo")
    platform: Mapped[str] = mapped_column(String(32), default="instagram")
    objective: Mapped[str] = mapped_column(String(64), default="reach")
    content_tier: Mapped[str] = mapped_column(String(32), default="STANDARD", index=True)
    rationale: Mapped[str] = mapped_column(Text, default="")
    media_query: Mapped[str] = mapped_column(Text, default="")
    creative_brief_json: Mapped[str] = mapped_column(Text, default="{}")
    research_refs_json: Mapped[str] = mapped_column(Text, default="[]")
    strategy_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SlotAsset(Base):
    __tablename__ = "slot_assets"
    __table_args__ = (UniqueConstraint("slot_id", "asset_id", name="uq_slot_asset"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("editorial_slots.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    origin: Mapped[str] = mapped_column(String(32), default="library", index=True)
    status: Mapped[str] = mapped_column(String(32), default="CANDIDATE", index=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_score: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReviewOption(Base):
    __tablename__ = "review_options"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("editorial_slots.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    option_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="READY", index=True)
    asset_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    caption: Mapped[str] = mapped_column(Text, default="")
    rationale: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReviewFeedback(Base):
    __tablename__ = "review_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("editorial_slots.id", ondelete="CASCADE"), index=True)
    option_id: Mapped[int | None] = mapped_column(ForeignKey("review_options.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class AssetEmbedding(Base):
    __tablename__ = "asset_embeddings"
    __table_args__ = (UniqueConstraint("asset_id", "model", name="uq_asset_embedding_model"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    source_text: Mapped[str] = mapped_column(Text, default="")
    vector_json: Mapped[str] = mapped_column(Text, nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReviewDelivery(Base):
    __tablename__ = "review_deliveries"
    __table_args__ = (UniqueConstraint("channel", "option_id", name="uq_review_delivery_channel_option"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    option_id: Mapped[int] = mapped_column(ForeignKey("review_options.id", ondelete="CASCADE"), index=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("editorial_slots.id", ondelete="CASCADE"), index=True)
    external_message_id: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(32), default="SENT", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ConnectorCursor(Base):
    __tablename__ = "connector_cursors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    connector: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    cursor: Mapped[str] = mapped_column(String(500), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AssetFingerprint(Base):
    __tablename__ = "asset_fingerprints"
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    algorithm: Mapped[str] = mapped_column(String(32), default="dhash64")
    hash_hex: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ProfilePolicy(Base):
    __tablename__ = "profile_policies"
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    primary_platform: Mapped[str] = mapped_column(String(32), default="")
    allowed_formats_json: Mapped[str] = mapped_column(Text, default='["photo","carousel"]')
    generation_mode: Mapped[str] = mapped_column(String(64), default="existing_media")
    region: Mapped[str] = mapped_column(String(32), default="PL")
    language: Mapped[str] = mapped_column(String(16), default="pl")
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    operator_timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    audience_timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    autonomy_enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    analytics_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    publishing_enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    daily_post_cap: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReferenceItem(Base):
    __tablename__ = "reference_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    source_url: Mapped[str] = mapped_column(String(1500), default="")
    reference_type: Mapped[str] = mapped_column(String(64), default="general", index=True)
    thumbnail_url: Mapped[str] = mapped_column(String(1500), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    license_usage: Mapped[str] = mapped_column(String(250), default="")
    performance_context_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(32), default="DISCOVERED", index=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class BusinessEvent(Base):
    __tablename__ = "business_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), default="", index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    external_user_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    tracking_key: Mapped[str] = mapped_column(String(250), default="", index=True)
    content_tier: Mapped[str] = mapped_column(String(32), default="STANDARD", index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    raw_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class AdPolicy(Base):
    __tablename__ = "ad_policies"
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    mode: Mapped[str] = mapped_column(String(32), default="RECOMMEND", index=True)
    external_writes_enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    max_daily_budget: Mapped[float] = mapped_column(Float, default=50.0)
    max_test_daily_budget: Mapped[float] = mapped_column(Float, default=20.0)
    max_daily_increase_pct: Mapped[float] = mapped_column(Float, default=30.0)
    max_cpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    allowed_platforms_json: Mapped[str] = mapped_column(Text, default='["meta","tiktok","google"]')
    ad_safe_required: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AdAccount(Base):
    __tablename__ = "ad_accounts"
    __table_args__ = (UniqueConstraint("profile_id","platform","external_account_id",name="uq_ad_account_external"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_account_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    name: Mapped[str] = mapped_column(String(250), default="")
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    status: Mapped[str] = mapped_column(String(32), default="DISCONNECTED", index=True)
    capabilities_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AdCampaign(Base):
    __tablename__ = "ad_campaigns"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    content_campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    ad_account_id: Mapped[int | None] = mapped_column(ForeignKey("ad_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_campaign_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    name: Mapped[str] = mapped_column(String(250), default="")
    objective: Mapped[str] = mapped_column(String(64), default="TRAFFIC")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    daily_budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AdGroup(Base):
    __tablename__ = "ad_groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("ad_campaigns.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    external_group_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    name: Mapped[str] = mapped_column(String(250), default="")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    daily_budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    targeting_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AdCreative(Base):
    __tablename__ = "ad_creatives"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    content_campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("ad_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("ad_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"), nullable=True, index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_creative_id: Mapped[str] = mapped_column(String(250), default="", index=True)
    content_tier: Mapped[str] = mapped_column(String(32), default="STANDARD", index=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    ad_safe_status: Mapped[str] = mapped_column(String(32), default="UNREVIEWED", index=True)
    policy_gate_json: Mapped[str] = mapped_column(Text, default="{}")
    copy: Mapped[str] = mapped_column(Text, default="")
    cta: Mapped[str] = mapped_column(String(64), default="")
    landing_url: Mapped[str] = mapped_column(String(1500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AdPerformanceSnapshot(Base):
    __tablename__ = "ad_performance_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("ad_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    creative_id: Mapped[int | None] = mapped_column(ForeignKey("ad_creatives.id", ondelete="SET NULL"), nullable=True, index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    impressions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clicks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spend: Mapped[float | None] = mapped_column(Float, nullable=True)
    conversions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    raw_json: Mapped[str] = mapped_column(Text, default="{}")


class AdRecommendation(Base):
    __tablename__ = "ad_recommendations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), default="meta", index=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"), nullable=True, index=True)
    creative_id: Mapped[int | None] = mapped_column(ForeignKey("ad_creatives.id", ondelete="SET NULL"), nullable=True, index=True)
    recommendation_type: Mapped[str] = mapped_column(String(64), default="TEST_CREATIVE", index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[str] = mapped_column(Text, default="")
    proposed_json: Mapped[str] = mapped_column(Text, default="{}")
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AdActionLog(Base):
    __tablename__ = "ad_action_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(32), default="", index=True)
    entity_type: Mapped[str] = mapped_column(String(32), default="")
    entity_id: Mapped[str] = mapped_column(String(250), default="")
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(64), default="content_os")
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", index=True)
    before_json: Mapped[str] = mapped_column(Text, default="{}")
    after_json: Mapped[str] = mapped_column(Text, default="{}")
    reason: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False, index=True)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(120), nullable=False)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class PublicationAttempt(Base):
    __tablename__ = "publication_attempts"
    __table_args__ = (UniqueConstraint("post_id", "platform", name="uq_post_publication_platform"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    staged_urls_json: Mapped[str] = mapped_column(Text, default="[]")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    not_before: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PostDistribution(Base):
    """Concrete destination; Post.status remains a compatibility projection only."""
    __tablename__ = "post_distributions"
    __table_args__ = (UniqueConstraint("post_id", "platform", name="uq_post_distribution_platform"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32))
    connection_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    account_id: Mapped[str] = mapped_column(String(250), default="")
    remote_id: Mapped[str] = mapped_column(String(250), default="")
    state: Mapped[str] = mapped_column(String(32), default="UNSCHEDULED", index=True)
    intended_at: Mapped[datetime | None] = mapped_column(DateTime)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    permalink: Mapped[str] = mapped_column(Text, default="")
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime)
    error: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=0)
    operations: Mapped[list[PublicationOperation]] = relationship(cascade="all, delete-orphan")


class PublicationOperation(Base):
    """Append-only events: STARTED and terminal result share an operation key."""
    __tablename__ = "publication_operations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    distribution_id: Mapped[int] = mapped_column(ForeignKey("post_distributions.id", ondelete="CASCADE"), index=True)
    operation_key: Mapped[str] = mapped_column(String(64), index=True)
    operation: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(32))
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    remote_id: Mapped[str] = mapped_column(String(250), default="")
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ContentItem(Base):
    """Canonical content concept; production is execution history underneath it."""
    __tablename__ = "content_items"
    __table_args__ = (UniqueConstraint("profile_id", "item_key", name="uq_content_item_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id"), nullable=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("content_sessions.id"), nullable=True, index=True)
    item_key: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class VideoProject(Base):
    """Durable editable timeline document under a canonical ContentItem."""
    __tablename__ = "video_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    content_item_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    document_json: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, index=True)


class VideoProjectHistory(Base):
    """Bounded before/after snapshots for durable project undo and redo."""
    __tablename__ = "video_project_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("video_projects.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    before_title: Mapped[str] = mapped_column(String(250), nullable=False)
    before_document_json: Mapped[str] = mapped_column(Text, nullable=False)
    after_title: Mapped[str] = mapped_column(String(250), nullable=False)
    after_document_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_undone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProductionArtifact(Base):
    __tablename__ = "production_artifacts"
    __table_args__ = (UniqueConstraint("content_item_id", "artifact_key", name="uq_artifact_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    content_item_id: Mapped[int] = mapped_column(ForeignKey("content_items.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("production_artifacts.id"), nullable=True, index=True)
    slot_id: Mapped[int | None] = mapped_column(ForeignKey("editorial_slots.id"), nullable=True, unique=True)
    artifact_key: Mapped[str] = mapped_column(String(120))
    identity_profile_id: Mapped[int | None] = mapped_column(ForeignKey("identity_profiles.id"), nullable=True, index=True)
    identity_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    artifact_type: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(250))
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    production_spec_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    blocker: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(40), default="operator")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ArtifactAsset(Base):
    __tablename__ = "artifact_assets"
    artifact_id: Mapped[int] = mapped_column(ForeignKey("production_artifacts.id"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ArtifactEvent(Base):
    __tablename__ = "artifact_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("production_artifacts.id"), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(40))
    revision: Mapped[int] = mapped_column(Integer)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class IdentityProfile(Base):
    """Workspace-owned person/character definition; never a provider credential."""
    __tablename__ = "identity_profiles"
    __table_args__ = (UniqueConstraint("workspace_id", "slug", name="uq_identity_workspace_slug"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    slug: Mapped[str] = mapped_column(String(120))
    display_name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    identity_type: Mapped[str] = mapped_column(String(40))
    classification: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    visual_authorization: Mapped[str] = mapped_column(String(24), default="PENDING")
    voice_authorization: Mapped[str] = mapped_column(String(24), default="PENDING")
    commercial_use: Mapped[str] = mapped_column(String(24), default="PENDING")
    default_language: Mapped[str] = mapped_column(String(32), default="")
    personality_guidance: Mapped[str] = mapped_column(Text, default="")
    appearance_guidance: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[str] = mapped_column(Text, default="operator")
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class IdentityReference(Base):
    __tablename__ = "identity_references"
    identity_profile_id: Mapped[int] = mapped_column(ForeignKey("identity_profiles.id"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(32), primary_key=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class IdentityAvailability(Base):
    __tablename__ = "identity_availability"
    identity_profile_id: Mapped[int] = mapped_column(ForeignKey("identity_profiles.id"), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)


class ProfileIdentityDefault(Base):
    __tablename__ = "profile_identity_defaults"
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    identity_profile_id: Mapped[int] = mapped_column(ForeignKey("identity_profiles.id"), index=True)


class IdentityRevision(Base):
    __tablename__ = "identity_revisions"
    identity_profile_id: Mapped[int] = mapped_column(ForeignKey("identity_profiles.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    definition_json: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
