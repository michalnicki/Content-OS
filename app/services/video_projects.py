"""Durable, frame-based VideoProject documents under ContentItem."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update as sql_update
from sqlalchemy.orm import Session

from ..models import Asset, ContentItem, Profile, VideoProject
from . import workspace_scope
from .tenancy import TenantAccessDenied, TenantContext


class Canvas(BaseModel):
    model_config = ConfigDict(extra="forbid")
    width: int = Field(default=1080, ge=1, le=16384)
    height: int = Field(default=1920, ge=1, le=16384)
    fps_num: int = Field(default=30, ge=1, le=240000)
    fps_den: int = Field(default=1, ge=1, le=10000)


class Clip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=120)
    asset_id: int = Field(gt=0)
    start_frame: int = Field(ge=0)
    duration_frames: int = Field(gt=0)
    source_in_us: int = Field(default=0, ge=0)
    source_out_us: int = Field(gt=0)

    @model_validator(mode="after")
    def valid_source_range(self):
        if self.source_out_us <= self.source_in_us:
            raise ValueError("source_out_us must be greater than source_in_us")
        return self


class Caption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=120)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=4000)
    line_breaks: list[int] = Field(default_factory=list, max_length=100)
    style: dict[str, str | int | float | bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_caption_range(self):
        if self.end_frame <= self.start_frame:
            raise ValueError("caption end_frame must be greater than start_frame")
        if any(point <= 0 or point >= len(self.text) for point in self.line_breaks):
            raise ValueError("caption line_breaks must point inside the text")
        if self.line_breaks != sorted(set(self.line_breaks)):
            raise ValueError("caption line_breaks must be unique and ordered")
        return self


class Track(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=120)
    type: Literal["VIDEO", "AUDIO", "CAPTION"]
    clips: list[Clip] = Field(default_factory=list, max_length=1000)
    captions: list[Caption] = Field(default_factory=list, max_length=2000)

    @model_validator(mode="after")
    def content_matches_track_type(self):
        if self.type == "CAPTION" and self.clips:
            raise ValueError("CAPTION tracks contain captions, not clips")
        if self.type != "CAPTION" and self.captions:
            raise ValueError("Only CAPTION tracks may contain captions")
        return self


class TimelineDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    canvas: Canvas = Field(default_factory=Canvas)
    tracks: list[Track] = Field(default_factory=lambda: [
        Track(id="video", type="VIDEO"),
        Track(id="audio", type="AUDIO"),
        Track(id="captions", type="CAPTION"),
    ], max_length=100)

    @model_validator(mode="after")
    def unique_timeline_ids(self):
        ids: list[str] = []
        for track in self.tracks:
            ids.append(track.id)
            ids.extend(clip.id for clip in track.clips)
            ids.extend(caption.id for caption in track.captions)
        if len(ids) != len(set(ids)):
            raise ValueError("track, clip, and caption IDs must be unique within a project")
        return self


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: str
    content_item_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=250)
    document: TimelineDocument = Field(default_factory=TimelineDocument)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=250)
    document: TimelineDocument


class ProjectConflict(Exception):
    """The caller's project revision is no longer current."""


def serialize(row: VideoProject) -> dict:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "profile_id": row.profile_id,
        "content_item_id": row.content_item_id,
        "title": row.title,
        "document": json.loads(row.document_json),
        "revision": row.revision,
        "created_by": row.created_by,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _validate_assets(db: Session, profile_id: str, document: TimelineDocument) -> None:
    clips = [(track.type, clip) for track in document.tracks for clip in track.clips]
    if not clips:
        return
    ids = {clip.asset_id for _, clip in clips}
    assets = {asset.id: asset for asset in db.scalars(select(Asset).where(Asset.id.in_(ids))).all()}
    for track_type, clip in clips:
        asset = assets.get(clip.asset_id)
        if not asset or asset.profile_id != profile_id:
            raise TenantAccessDenied("Timeline asset is outside the active profile/workspace")
        if track_type == "VIDEO" and asset.media_type != "video":
            raise ValueError("VIDEO clips must reference video Assets")
        if track_type == "AUDIO" and asset.media_type not in {"audio", "video"}:
            raise ValueError("AUDIO clips must reference audio or video Assets")
        expected_frames = ((clip.source_out_us - clip.source_in_us)
                           * document.canvas.fps_num
                           / (1_000_000 * document.canvas.fps_den))
        if abs(expected_frames - clip.duration_frames) > 1:
            raise ValueError("clip duration_frames must match its source range within one frame")


def _get(db: Session, context: TenantContext, project_id: int) -> VideoProject:
    row = db.scalar(select(VideoProject).join(
        Profile, Profile.id == VideoProject.profile_id,
    ).where(
        VideoProject.id == project_id,
        VideoProject.workspace_id == context.workspace_id,
        Profile.workspace_id == context.workspace_id,
    ))
    if not row:
        raise TenantAccessDenied("VideoProject not found in active workspace")
    return row


def create(db: Session, context: TenantContext, request: ProjectCreate) -> VideoProject:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    profile = workspace_scope.require_profile(db, context, request.profile_id)
    item = db.scalar(select(ContentItem).where(
        ContentItem.id == request.content_item_id,
        ContentItem.workspace_id == context.workspace_id,
        ContentItem.profile_id == profile.id,
    ))
    if not item:
        raise TenantAccessDenied("ContentItem is outside the active profile/workspace")
    _validate_assets(db, profile.id, request.document)
    row = VideoProject(
        workspace_id=context.workspace_id,
        profile_id=profile.id,
        content_item_id=item.id,
        title=request.title.strip(),
        document_json=request.document.model_dump_json(),
        revision=1,
        created_by=context.user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get(db: Session, context: TenantContext, project_id: int) -> VideoProject:
    return _get(db, context, project_id)


def update(db: Session, context: TenantContext, project_id: int, request: ProjectUpdate) -> VideoProject:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row = _get(db, context, project_id)
    _validate_assets(db, row.profile_id, request.document)
    result = db.execute(sql_update(VideoProject).where(
        VideoProject.id == row.id,
        VideoProject.workspace_id == context.workspace_id,
        VideoProject.revision == request.revision,
    ).values(
        title=request.title.strip(),
        document_json=request.document.model_dump_json(),
        revision=VideoProject.revision + 1,
        updated_at=datetime.utcnow(),
    ))
    if result.rowcount != 1:
        db.rollback()
        raise ProjectConflict("VideoProject changed; reload and retry with the current revision")
    db.commit()
    db.refresh(row)
    return row
