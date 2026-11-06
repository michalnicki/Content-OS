from __future__ import annotations
import mimetypes
import uuid
from pathlib import Path
from typing import Any
from . import meta_api, tiktok_api, r2_api, google_drive_api


def _publish_key(profile_id: str, path: str) -> str:
    p=Path(path)
    return f"publish/{profile_id}/{uuid.uuid4().hex}{p.suffix.lower()}"


def stage_media(profile_id: str, local_path: str) -> str:
    if local_path.startswith("drive:"):
        resolved = google_drive_api.download_file(local_path[6:])
        local_path = str(resolved)
    mime,_=mimetypes.guess_type(local_path)
    return r2_api.upload(local_path, _publish_key(profile_id, local_path), mime)


def publish_to_platform(profile_id: str, platform: str, post_format: str, caption: str, asset_paths: list[str], title: str = "") -> dict[str, Any]:
    urls=prepare_media_urls(profile_id,platform,asset_paths)
    return publish_prepared(profile_id,platform,post_format,caption,asset_paths,urls,title)


def prepare_media_urls(profile_id: str, platform: str, asset_paths: list[str]) -> list[str]:
    platform=platform.lower().strip()
    if platform=="facebook":
        # Page photos can be uploaded directly from the local machine through
        # the Graph API multipart endpoint; a public R2 bucket is not required.
        return []
    if platform in {"instagram","tiktok"} and asset_paths:
        return [stage_media(profile_id,p) for p in asset_paths]
    return []

def publish_prepared(profile_id: str, platform: str, post_format: str, caption: str,
                     asset_paths: list[str], urls: list[str], title: str = "") -> dict[str, Any]:
    platform=platform.lower().strip()
    if platform=="instagram":
        if post_format=="carousel" or len(urls)>1:
            return {"platform":platform,"result":meta_api.publish_instagram_carousel(urls,caption,profile_id=profile_id)}
        if post_format=="reel":
            if not urls: raise ValueError("Reel wymaga pliku wideo")
            return {"platform":platform,"result":meta_api.publish_instagram_reel(urls[0],caption,profile_id=profile_id)}
        if not urls: raise ValueError("Instagram photo wymaga assetu")
        return {"platform":platform,"result":meta_api.publish_instagram_photo(urls[0],caption,profile_id=profile_id)}
    if platform=="facebook":
        if asset_paths:
            if len(asset_paths)>1:
                raise ValueError("Facebook publish obsługuje jeden obraz w tym przepływie.")
            if urls:
                return {"platform":platform,"result":meta_api.publish_facebook_photo(urls[0],caption,profile_id=profile_id)}
            path=asset_paths[0]
            if path.startswith("drive:"):
                path=str(google_drive_api.download_file(path[6:]))
            return {"platform":platform,"result":meta_api.publish_facebook_local_photo(path,caption,profile_id=profile_id)}
        return {"platform":platform,"result":meta_api.publish_facebook_text(caption,profile_id=profile_id)}
    if platform=="tiktok":
        if post_format=="reel" or (asset_paths and Path(asset_paths[0]).suffix.lower() in {".mp4",".mov",".webm"}):
            if not urls: raise ValueError("TikTok video wymaga pliku")
            return {"platform":platform,"result":tiktok_api.publish_video_url(urls[0],caption,profile_id=profile_id)}
        if not urls: raise ValueError("TikTok photo wymaga assetu")
        return {"platform":platform,"result":tiktok_api.publish_photo(urls,title=title,description=caption,profile_id=profile_id)}
    raise ValueError(f"Nieobsługiwana platforma: {platform}")
