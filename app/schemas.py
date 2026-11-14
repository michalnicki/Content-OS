from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    name: str
    profile_type: str
    description: str
    active: bool
    tone_prompt: str = ""
    media_folder: str = ""

class ProfileCreate(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=120)
    profile_type: str = "brand"
    description: str = ""
    tone_prompt: str = ""
    media_folder: str = ""

class ProfileUpdate(BaseModel):
    media_folder: str | None = None
    tone_prompt: str | None = None


class CampaignCreate(BaseModel):
    profile_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=250)
    description: str = ""
    brief: str = ""
    objective: str = "awareness"
    status: Literal["DRAFT", "PLANNED", "ACTIVE", "PAUSED", "COMPLETED", "ARCHIVED"] = "DRAFT"
    start_at: datetime | None = None
    end_at: datetime | None = None
    operator_timezone: str = "Europe/Warsaw"
    audience_timezone: str = "Europe/Warsaw"
    target_platforms: list[str] = Field(default_factory=list)
    campaign_type: str = "content"
    kpi_targets: dict[str, float | int | str] = Field(default_factory=dict)


class CampaignUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    description: str | None = None
    brief: str | None = None
    objective: str | None = None
    status: Literal["DRAFT", "PLANNED", "ACTIVE", "PAUSED", "COMPLETED", "ARCHIVED"] | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    operator_timezone: str | None = None
    audience_timezone: str | None = None
    target_platforms: list[str] | None = None
    campaign_type: str | None = None
    kpi_targets: dict[str, float | int | str] | None = None


class CampaignOut(BaseModel):
    id: int
    workspace_id: str
    profile_id: str
    name: str
    description: str
    brief: str
    objective: str
    status: str
    start_at: datetime | None
    end_at: datetime | None
    operator_timezone: str
    audience_timezone: str
    target_platforms: list[str]
    campaign_type: str
    kpi_targets: dict
    created_at: datetime
    updated_at: datetime


class WorkspaceOut(BaseModel):
    id: str
    name: str
    kind: str


class OnboardingWorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class OnboardingProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    profile_type: Literal["creator", "brand", "personal", "agency-client"]
    description: str = Field(default="", max_length=2000)



class BrandKitUpdate(BaseModel):
    category: str = Field(default="", max_length=80)
    website_url: str = Field(default="", max_length=500)
    tagline: str = Field(default="", max_length=250)
    primary_color: str = Field(default="#F2A07B", max_length=16)
    secondary_color: str = Field(default="#1E252B", max_length=16)
    accent_color: str = Field(default="#C9F27B", max_length=16)
    heading_font: str = Field(default="Manrope", max_length=120)
    body_font: str = Field(default="Inter", max_length=120)
    brand_voice: str = Field(default="", max_length=4000)
    visual_direction: str = Field(default="", max_length=4000)
    content_pillars: list[str] = Field(default_factory=list, max_length=12)
    target_audience: str = Field(default="", max_length=4000)
    reference_asset_ids: list[int] = Field(default_factory=list, max_length=24)
    logo_path: str = Field(default="", max_length=1000)
    source: Literal["manual","suggested","imported"] = "manual"

class BrandKitOut(BrandKitUpdate):
    profile_id: str

class BrandSuggestionRequest(BaseModel):
    category: str = Field(default="", max_length=80)
    name: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=2000)

class ProviderResourceSelectRequest(BaseModel):
    resource_id: str = Field(min_length=1, max_length=250)
    resource_type: str = Field(min_length=1, max_length=64)

ProviderCapabilityValue = Literal["analytics", "publish", "ads_read", "ads_write"]

class ProviderConnectRequest(BaseModel):
    profile_id: str | None = Field(default=None, min_length=1, max_length=64)
    provider: str = Field(default="fake", min_length=1, max_length=64)
    connection_type: str = Field(default="social", min_length=1, max_length=64)
    capabilities: list[ProviderCapabilityValue] = Field(min_length=1, max_length=4)

class ProviderReconnectRequest(BaseModel):
    capabilities: list[ProviderCapabilityValue] | None = Field(default=None, min_length=1, max_length=4)

class ProviderConnectionOut(BaseModel):
    id: int
    profile_id: str | None = None
    provider: str
    connection_type: str = "social"
    status: Literal["disconnected", "connecting", "connected", "error", "reauth_required", "degraded", "expired"]
    external_account_id: str = ""
    external_account_label: str = ""
    capabilities: list[ProviderCapabilityValue] = Field(default_factory=list)
    granted_scopes: list[str] = Field(default_factory=list)
    token_expires_at: datetime | None = None
    expires_at: datetime | None = None
    refresh_supported: bool = False
    connected_at: datetime | None = None
    disconnected_at: datetime | None = None
    last_error: str = ""
    health: str = "unknown"
    health_checked_at: datetime | None = None
    last_verified_at: datetime | None = None
    metadata: dict = Field(default_factory=dict)

class ProviderConnectStartOut(BaseModel):
    connection: ProviderConnectionOut
    authorization_url: str
    state_expires_at: datetime

class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    profile_id: str
    source: str = "local_folder"
    filename: str
    path: str
    media_type: str
    status: str
    ai_score: float | None = None
    visual_rubric_id: str | None = None
    tags: str = "[]"
    index_status: str = "PENDING"
    index_attempts: int = 0
    index_error: str = ""
    index_not_before: datetime | None = None
    indexed_at: datetime | None = None
    created_at: datetime

class ManualCopySuggestRequest(BaseModel):
    topic: str = Field(default="", max_length=2000)
    existing_copy: str = Field(default="", max_length=5000)
    asset_id: int | None = None


class UpdateSettingsRequest(BaseModel):
    auto_update_on_start: bool | None = None
    background_auto_update: bool | None = None


class PostCreate(BaseModel):
    profile_id: str
    campaign_id: int | None = None
    title: str = ""
    format: Literal["photo", "carousel", "reel", "text"] = "photo"
    category: str = ""
    content_tier: Literal["STANDARD","SFW_ACQUISITION","TEASER","SUBSCRIBER","PPV","CUSTOM"] = "STANDARD"
    caption: str = ""
    platforms: list[str] = Field(default_factory=list)
    publish_at: datetime | None = None
    asset_ids: list[int] = Field(default_factory=list)

class PostUpdate(BaseModel):
    title: str | None = None
    category: str | None = None
    content_tier: Literal["STANDARD","SFW_ACQUISITION","TEASER","SUBSCRIBER","PPV","CUSTOM"] | None = None
    caption: str | None = None
    platforms: list[str] | None = None
    publish_at: datetime | None = None

class PostOut(BaseModel):
    id: int
    profile_id: str
    campaign_id: int | None = None
    title: str
    format: str
    category: str
    content_tier: str
    caption: str
    platforms: list[str]
    status: str
    publish_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    assets: list[AssetOut] = Field(default_factory=list)
    meta_scheduled: bool = False
    review_state: str = "IN_REVIEW"
    distributions: list[dict] = Field(default_factory=list)

class StatusUpdate(BaseModel):
    status: str

class SlotScheduleUpdate(BaseModel):
    scheduled_for: datetime

class OverviewOut(BaseModel):
    profile_id: str
    counts: dict[str, int]
    total_assets: int
    total_posts: int
    next_posts: list[PostOut]

class ScanResult(BaseModel):
    profile_id: str
    scanned: int
    added: int
    skipped: int
    errors: list[str] = Field(default_factory=list)

class AIStatusOut(BaseModel):
    connected: bool
    model: str
    reasoning_effort: str

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    model: str | None = None

class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    profile_id: str
    role: str
    content: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    created_at: datetime

class ChatReplyOut(BaseModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    usage: dict[str, int | None] = Field(default_factory=dict)

class AdvisorMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

class AdvisorWarningOut(BaseModel):
    code: str
    severity: Literal["policy_violation", "needs_verification", "strategic_caution"]
    message: str
    source_url: str | None = None

class AdvisorReplyOut(BaseModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    warnings: list[AdvisorWarningOut] = Field(default_factory=list)
    usage: dict[str, int | None] = Field(default_factory=dict)

class IntegrationStatusOut(BaseModel):
    key: str
    name: str
    configured: bool
    connected: bool
    detail: str = ""
    capabilities: list[str] = Field(default_factory=list)


class ProfilePolicyOut(BaseModel):
    profile_id: str
    primary_platform: str
    allowed_formats: list[str]
    generation_mode: str
    region: str
    language: str
    timezone: str
    operator_timezone: str
    audience_timezone: str
    autonomy_enabled: bool
    analytics_enabled: bool
    publishing_enabled: bool
    daily_post_cap: int

class ProfilePolicyUpdate(BaseModel):
    primary_platform: str | None = None
    allowed_formats: list[str] | None = None
    generation_mode: Literal["existing_media", "fixed_comfy_workflow"] | None = None
    region: str | None = None
    language: str | None = None
    timezone: str | None = None
    operator_timezone: str | None = None
    audience_timezone: str | None = None
    autonomy_enabled: bool | None = None
    analytics_enabled: bool | None = None
    publishing_enabled: bool | None = None
    daily_post_cap: int | None = Field(default=None, ge=1, le=10)


class ReviewOptionEdit(BaseModel):
    caption: str = Field(min_length=1, max_length=20000)
    note: str = Field(default="", max_length=2000)


class LibraryReviewCreate(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=10)
    theme: str = Field(min_length=1, max_length=250)
    objective: str = Field(default="reach", max_length=64)
    platform: str | None = Field(default=None, max_length=32)
    copy_variants: int = Field(default=3, ge=1, le=3)
    scheduled_for: datetime | None = None


class BusinessEventCreate(BaseModel):
    event_type: Literal[
        "PROFILE_VISIT","LINK_CLICK","MONETIZATION_VISIT","FREE_FOLLOW",
        "PAID_SUB","DM","PPV_PURCHASE","CUSTOM_PURCHASE","REVENUE"
    ]
    platform: str = Field(default="", max_length=32)
    post_id: int | None = None
    external_user_id: str = Field(default="", max_length=250)
    tracking_key: str = Field(default="", max_length=250)
    content_tier: Literal["STANDARD","SFW_ACQUISITION","TEASER","SUBSCRIBER","PPV","CUSTOM"] = "STANDARD"
    quantity: int = Field(default=1, ge=1, le=1000000)
    amount: float | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    occurred_at: datetime | None = None
    raw: dict = Field(default_factory=dict)


class ReferenceItemCreate(BaseModel):
    source_url: str = Field(default="", max_length=1500)
    reference_type: Literal["general","pose","lighting","outfit","framing","location","motion","camera_movement"] = "general"
    thumbnail_url: str = Field(default="", max_length=1500)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=50)
    license_usage: str = Field(default="", max_length=250)
    performance_context: dict = Field(default_factory=dict)
    status: Literal["DISCOVERED","SHORTLISTED","APPROVED","REJECTED"] = "DISCOVERED"


class AdPolicyUpdate(BaseModel):
    enabled: bool | None = None
    mode: Literal["OBSERVE","RECOMMEND","APPROVE","AUTOPILOT"] | None = None
    external_writes_enabled: bool | None = None
    currency: str | None = Field(default=None,min_length=3,max_length=8)
    max_daily_budget: float | None = Field(default=None,ge=0,le=1000000)
    max_test_daily_budget: float | None = Field(default=None,ge=0,le=1000000)
    max_daily_increase_pct: float | None = Field(default=None,ge=0,le=500)
    max_cpa: float | None = Field(default=None,ge=0,le=1000000)
    allowed_platforms: list[Literal["meta","tiktok","google"]] | None = None
    ad_safe_required: bool | None = None

class AdRecommendationDecision(BaseModel):
    decision: Literal["APPROVE","REJECT"]
    note: str = Field(default="",max_length=2000)

class AdCreativeCreate(BaseModel):
    platform: Literal["meta","tiktok","google"]
    post_id: int | None = None
    asset_id: int | None = None
    content_tier: Literal["STANDARD","SFW_ACQUISITION","TEASER","SUBSCRIBER","PPV","CUSTOM"] = "STANDARD"
    copy: str = Field(default="",max_length=20000)
    cta: str = Field(default="",max_length=64)
    landing_url: str = Field(default="",max_length=1500)

class AdPerformanceCreate(BaseModel):
    platform: Literal["meta","tiktok","google"]
    campaign_id: int | None = None
    creative_id: int | None = None
    impressions: int | None = Field(default=None,ge=0)
    clicks: int | None = Field(default=None,ge=0)
    spend: float | None = Field(default=None,ge=0)
    conversions: int | None = Field(default=None,ge=0)
    revenue: float | None = Field(default=None,ge=0)
    currency: str = Field(default="USD",min_length=3,max_length=8)
    captured_at: datetime | None = None
    raw: dict = Field(default_factory=dict)


class ComfyGenerateRequest(BaseModel):
    model_config = {"extra": "forbid"}
    user_brief: str = Field(min_length=3, max_length=4000)
    format: Literal["post", "square", "story", "landscape"] = "post"

class ComfyCollectRequest(BaseModel):
    template_id: str = Field(default="", max_length=80)
