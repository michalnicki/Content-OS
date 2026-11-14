"""Durable, frame-based VideoProject documents under ContentItem."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete as sql_delete, select, update as sql_update
from sqlalchemy.orm import Session

from ..models import Asset, ContentItem, Profile, VideoProject, VideoProjectHistory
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


class HistoryActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class SplitClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["split_clip"]
    clip_id: str = Field(min_length=1, max_length=120)
    split_frame: int = Field(ge=1)
    new_clip_id: str = Field(min_length=1, max_length=120)


class TrimClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["trim_clip"]
    clip_id: str = Field(min_length=1, max_length=120)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)


class MoveClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["move_clip"]
    clip_id: str = Field(min_length=1, max_length=120)
    start_frame: int = Field(ge=0)
    target_track_id: str | None = Field(default=None, min_length=1, max_length=120)


class InsertClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["insert_clip"]
    clip_id: str = Field(min_length=1, max_length=120)
    target_clip_id: str = Field(min_length=1, max_length=120)
    position: Literal["before", "after"]


class DeleteClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["delete_clip"]
    clip_id: str = Field(min_length=1, max_length=120)


class RippleDelete(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["ripple_delete"]
    clip_id: str = Field(min_length=1, max_length=120)


TimelineOperation = Annotated[
    SplitClip | TrimClip | MoveClip | InsertClip | DeleteClip | RippleDelete,
    Field(discriminator="op"),
]


class ProjectOperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    operation: TimelineOperation


class ProjectConflict(Exception):
    """The caller's project revision is no longer current."""


HISTORY_LIMIT = 100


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
    return _save_change(
        db, context, row, request.revision, request.title.strip(),
        request.document.model_dump_json(),
    )


def _save_change(
    db: Session,
    context: TenantContext,
    row: VideoProject,
    revision: int,
    title: str,
    document_json: str,
) -> VideoProject:
    """Atomically CAS the project and append its before/after history snapshot."""
    before_title = row.title
    before_document_json = row.document_json
    result = db.execute(sql_update(VideoProject).where(
        VideoProject.id == row.id,
        VideoProject.workspace_id == context.workspace_id,
        VideoProject.revision == revision,
    ).values(
        title=title,
        document_json=document_json,
        revision=VideoProject.revision + 1,
        updated_at=datetime.utcnow(),
    ))
    if result.rowcount != 1:
        db.rollback()
        raise ProjectConflict("VideoProject changed; reload and retry with the current revision")

    # A fresh edit after undo discards the redo branch for this project only.
    db.execute(sql_delete(VideoProjectHistory).where(
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
        VideoProjectHistory.is_undone.is_(True),
    ))
    db.add(VideoProjectHistory(
        project_id=row.id,
        workspace_id=context.workspace_id,
        before_title=before_title,
        before_document_json=before_document_json,
        after_title=title,
        after_document_json=document_json,
        is_undone=False,
    ))
    # Bound storage while retaining the newest HISTORY_LIMIT edits.
    old_ids = db.scalars(select(VideoProjectHistory.id).where(
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
    ).order_by(VideoProjectHistory.id.desc()).offset(HISTORY_LIMIT)).all()
    if old_ids:
        db.execute(sql_delete(VideoProjectHistory).where(VideoProjectHistory.id.in_(old_ids)))
    db.commit()
    db.refresh(row)
    return row


def history_status(db: Session, context: TenantContext, project_id: int) -> dict:
    row = _get(db, context, project_id)
    can_undo = db.scalar(select(VideoProjectHistory.id).where(
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
        VideoProjectHistory.is_undone.is_(False),
    ).order_by(VideoProjectHistory.id.desc()).limit(1)) is not None
    can_redo = db.scalar(select(VideoProjectHistory.id).where(
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
        VideoProjectHistory.is_undone.is_(True),
    ).order_by(VideoProjectHistory.id.asc()).limit(1)) is not None
    return {"project_id": row.id, "revision": row.revision,
            "can_undo": can_undo, "can_redo": can_redo}


def _restore_history(
    db: Session,
    context: TenantContext,
    project_id: int,
    revision: int,
    *,
    redo: bool,
) -> VideoProject:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row = _get(db, context, project_id)
    query = select(VideoProjectHistory).where(
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
        VideoProjectHistory.is_undone.is_(redo),
    )
    query = query.order_by(
        VideoProjectHistory.id.asc() if redo else VideoProjectHistory.id.desc()
    ).limit(1)
    entry = db.scalar(query)
    if entry is None:
        raise ProjectConflict("No project history is available for this action")

    title = entry.after_title if redo else entry.before_title
    document_json = entry.after_document_json if redo else entry.before_document_json
    result = db.execute(sql_update(VideoProject).where(
        VideoProject.id == row.id,
        VideoProject.workspace_id == context.workspace_id,
        VideoProject.revision == revision,
    ).values(
        title=title,
        document_json=document_json,
        revision=VideoProject.revision + 1,
        updated_at=datetime.utcnow(),
    ))
    if result.rowcount != 1:
        db.rollback()
        raise ProjectConflict("VideoProject changed; reload and retry with the current revision")
    transition = db.execute(sql_update(VideoProjectHistory).where(
        VideoProjectHistory.id == entry.id,
        VideoProjectHistory.project_id == row.id,
        VideoProjectHistory.workspace_id == context.workspace_id,
        VideoProjectHistory.is_undone.is_(redo),
    ).values(is_undone=not redo))
    if transition.rowcount != 1:
        db.rollback()
        raise ProjectConflict("VideoProject history changed; reload and retry")
    db.commit()
    db.refresh(row)
    return row


def undo(db: Session, context: TenantContext, project_id: int, request: HistoryActionRequest) -> VideoProject:
    return _restore_history(db, context, project_id, request.revision, redo=False)


def redo(db: Session, context: TenantContext, project_id: int, request: HistoryActionRequest) -> VideoProject:
    return _restore_history(db, context, project_id, request.revision, redo=True)


def _frames_to_us(frames: int, document: TimelineDocument) -> int:
    """Round frame time to the nearest source microsecond using the project FPS."""
    numerator = frames * 1_000_000 * document.canvas.fps_den
    denominator = document.canvas.fps_num
    return (numerator + denominator // 2) // denominator


def _find_clip(document: TimelineDocument, clip_id: str) -> tuple[Track, Clip]:
    matches = [(track, clip) for track in document.tracks for clip in track.clips if clip.id == clip_id]
    if len(matches) != 1:
        raise ValueError("clip_id must identify exactly one clip")
    return matches[0]


def _validate_no_collisions(document: TimelineDocument) -> None:
    """Clips on one track may touch but may not overlap; edits never ripple neighbors."""
    for track in document.tracks:
        if track.type == "CAPTION":
            continue
        ordered = sorted(track.clips, key=lambda clip: (clip.start_frame, clip.id))
        for left, right in zip(ordered, ordered[1:]):
            if right.start_frame < left.start_frame + left.duration_frames:
                raise ValueError(f"Clip collision on track '{track.id}'")


def _overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Half-open frame ranges overlap only when each starts before the other ends."""
    return start_a < end_b and start_b < end_a


def _apply_operation(document: TimelineDocument, operation: TimelineOperation) -> None:
    track, clip = _find_clip(document, operation.clip_id)
    clip_end = clip.start_frame + clip.duration_frames

    if isinstance(operation, DeleteClip):
        track.clips.remove(clip)

    elif isinstance(operation, RippleDelete):
        delete_start = clip.start_frame
        delete_end = clip_end
        # The first version never crops, splits, or silently drops intersecting
        # material. Inspect every track before mutating the in-memory document.
        for candidate_track in document.tracks:
            for candidate in candidate_track.clips:
                if candidate.id == clip.id:
                    continue
                if _overlaps(
                    candidate.start_frame,
                    candidate.start_frame + candidate.duration_frames,
                    delete_start,
                    delete_end,
                ):
                    raise ValueError("ripple_delete overlaps another clip")
            for caption in candidate_track.captions:
                if _overlaps(caption.start_frame, caption.end_frame, delete_start, delete_end):
                    raise ValueError("ripple_delete overlaps a caption")

        track.clips.remove(clip)
        for candidate_track in document.tracks:
            candidate_track.clips = [
                candidate.model_copy(update={"start_frame": candidate.start_frame - clip.duration_frames})
                if candidate.start_frame >= delete_end else candidate
                for candidate in candidate_track.clips
            ]
            candidate_track.captions = [
                caption.model_copy(update={
                    "start_frame": caption.start_frame - clip.duration_frames,
                    "end_frame": caption.end_frame - clip.duration_frames,
                }) if caption.start_frame >= delete_end else caption
                for caption in candidate_track.captions
            ]

    elif isinstance(operation, SplitClip):
        if not clip.start_frame < operation.split_frame < clip_end:
            raise ValueError("split_frame must be inside the clip")
        existing_ids = {item.id for item in document.tracks}
        existing_ids.update(clip.id for item in document.tracks for clip in item.clips)
        existing_ids.update(caption.id for item in document.tracks for caption in item.captions)
        if operation.new_clip_id in existing_ids:
            raise ValueError("new_clip_id must be unique within the project")
        left_frames = operation.split_frame - clip.start_frame
        source_split = clip.source_in_us + _frames_to_us(left_frames, document)
        if not clip.source_in_us < source_split < clip.source_out_us:
            raise ValueError("split_frame produces an invalid source range")
        original = clip.model_copy(update={
            "duration_frames": left_frames,
            "source_out_us": source_split,
        })
        second = clip.model_copy(update={
            "id": operation.new_clip_id,
            "start_frame": operation.split_frame,
            "duration_frames": clip_end - operation.split_frame,
            "source_in_us": source_split,
        })
        track.clips[track.clips.index(clip)] = original
        track.clips.append(second)

    elif isinstance(operation, TrimClip):
        if not clip.start_frame <= operation.start_frame < operation.end_frame <= clip_end:
            raise ValueError("trim range must be non-empty and inside the clip")
        if operation.start_frame == clip.start_frame and operation.end_frame == clip_end:
            raise ValueError("trim_clip must change the clip range")
        source_in = clip.source_in_us + _frames_to_us(operation.start_frame - clip.start_frame, document)
        source_out = clip.source_out_us - _frames_to_us(clip_end - operation.end_frame, document)
        if source_out <= source_in:
            raise ValueError("trim produces an invalid source range")
        trimmed = clip.model_copy(update={
            "start_frame": operation.start_frame,
            "duration_frames": operation.end_frame - operation.start_frame,
            "source_in_us": source_in,
            "source_out_us": source_out,
        })
        track.clips[track.clips.index(clip)] = trimmed

    elif isinstance(operation, MoveClip):
        target = track
        if operation.target_track_id is not None:
            matches = [candidate for candidate in document.tracks if candidate.id == operation.target_track_id]
            if len(matches) != 1:
                raise ValueError("target_track_id must identify exactly one track")
            target = matches[0]
        if target.type != track.type or target.type not in {"VIDEO", "AUDIO"}:
            raise ValueError("move_clip requires a compatible VIDEO or AUDIO track")
        moved = clip.model_copy(update={"start_frame": operation.start_frame})
        track.clips.remove(clip)
        target.clips.append(moved)

    elif isinstance(operation, InsertClip):
        target_track, target_clip = _find_clip(document, operation.target_clip_id)
        if clip.id == target_clip.id:
            raise ValueError("insert_clip cannot target the dragged clip")
        if track.type != "VIDEO" or target_track.id != track.id:
            raise ValueError("insert_clip requires two clips on the same VIDEO track")
        if any(candidate_track.type in {"AUDIO", "CAPTION"} and
               (candidate_track.clips or candidate_track.captions) for candidate_track in document.tracks):
            raise ValueError("insert_clip is blocked while AUDIO or CAPTION material exists")

        duration = clip.duration_frames
        source_start = clip.start_frame
        original = document.model_dump(mode="python")
        track.clips.remove(clip)
        # Close the source vacancy on this track, preserving all gaps among peers.
        track.clips = [
            candidate.model_copy(update={"start_frame": candidate.start_frame - duration})
            if candidate.start_frame > source_start else candidate
            for candidate in track.clips
        ]
        # Resolve target after closing the source vacancy, then insert at its edge.
        target_clip = next(candidate for candidate in track.clips if candidate.id == operation.target_clip_id)
        insert_start = target_clip.start_frame if operation.position == "before" else target_clip.start_frame + target_clip.duration_frames
        track.clips = [
            candidate.model_copy(update={"start_frame": candidate.start_frame + duration})
            if candidate.start_frame >= insert_start else candidate
            for candidate in track.clips
        ]
        track.clips.append(clip.model_copy(update={"start_frame": insert_start}))
        track.clips.sort(key=lambda candidate: (candidate.start_frame, candidate.id))
        # A drop that produces the identical frame layout is a true no-op.
        if document.model_dump(mode="python") == original:
            return

    _validate_no_collisions(document)


def execute_operation(
    db: Session,
    context: TenantContext,
    project_id: int,
    request: ProjectOperationRequest,
) -> VideoProject:
    """Validate and apply one deterministic operation with the project's revision CAS."""
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row = _get(db, context, project_id)
    if row.revision != request.revision:
        raise ProjectConflict("VideoProject changed; reload and retry with the current revision")
    document = TimelineDocument.model_validate(json.loads(row.document_json))
    _apply_operation(document, request.operation)
    # model_copy(update=...) is intentionally used by the editing primitives, but it
    # skips Pydantic validation. Re-validate the complete serialized document before
    # asset checks or the revision CAS so no invalid nested model can be persisted.
    document = TimelineDocument.model_validate(document.model_dump(mode="python"))
    if isinstance(request.operation, InsertClip) and document.model_dump(mode="json") == json.loads(row.document_json):
        return row
    _validate_assets(db, row.profile_id, document)
    return _save_change(
        db, context, row, request.revision, row.title, document.model_dump_json(),
    )
