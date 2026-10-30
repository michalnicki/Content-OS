from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    profile_type: str
    description: str
    active: bool
    tone_prompt: str = ""
    media_folder: str = ""

class ProfileUpdate(BaseModel):
    media_folder: str | None = None
    tone_prompt: str | None = None

class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    profile_id: str
    filename: str
    path: str
    media_type: str
    status: str
    ai_score: float | None = None
    created_at: datetime

class PostCreate(BaseModel):
    profile_id: str
    title: str = ""
    format: Literal["photo", "carousel", "reel", "text"] = "photo"
    category: str = ""
    caption: str = ""
    platforms: list[str] = Field(default_factory=lambda: ["instagram"])
    publish_at: datetime | None = None
    asset_ids: list[int] = Field(default_factory=list)

class PostUpdate(BaseModel):
    title: str | None = None
    category: str | None = None
    caption: str | None = None
    platforms: list[str] | None = None
    publish_at: datetime | None = None

class PostOut(BaseModel):
    id: int
    profile_id: str
    title: str
    format: str
    category: str
    caption: str
    platforms: list[str]
    status: str
    publish_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    assets: list[AssetOut] = Field(default_factory=list)

class StatusUpdate(BaseModel):
    status: str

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

class IntegrationStatusOut(BaseModel):
    key: str
    name: str
    configured: bool
    connected: bool
    detail: str = ""
    capabilities: list[str] = Field(default_factory=list)
