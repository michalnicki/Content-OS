from __future__ import annotations
import hashlib
import os
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Asset, Profile

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
SUPPORTED_EXTS = IMAGE_EXTS | VIDEO_EXTS

def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()

def ingest_path(db: Session, profile: Profile, path: Path, *, source: str = "local_folder") -> Asset | None:
    path = path.resolve()
    if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTS:
        return None
    digest = sha256_file(path)
    exists = db.scalar(select(Asset.id).where(Asset.profile_id == profile.id, Asset.content_hash == digest))
    if exists:
        return None
    media_type = "image" if path.suffix.lower() in IMAGE_EXTS else "video"
    asset = Asset(
        profile_id=profile.id, source=source, path=str(path), filename=path.name,
        media_type=media_type, content_hash=digest,
    )
    db.add(asset)
    db.flush()
    return asset


def scan_profile_folder(db: Session, profile: Profile) -> dict:
    root = Path(os.getenv("CONTENT_OS_MEDIA_ROOT", "./media")).resolve()
    folder = (root / profile.media_folder).resolve()
    result = {"profile_id": profile.id, "scanned": 0, "added": 0, "skipped": 0, "errors": []}
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=True)
    for path in folder.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTS:
            continue
        result["scanned"] += 1
        try:
            asset = ingest_path(db, profile, path)
            if asset is None:
                result["skipped"] += 1
                continue
            result["added"] += 1
        except Exception as exc:
            result["errors"].append(f"{path.name}: {exc}")
    db.commit()
    return result
