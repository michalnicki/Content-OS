from __future__ import annotations
import io
import os
import re
from pathlib import Path
from typing import Any
from .integration_base import IntegrationStatus

SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/photospicker.mediaitems.readonly",
]
ROOT = Path(__file__).resolve().parents[2]
CREDENTIALS_FILE = Path(os.getenv("GOOGLE_DRIVE_CREDENTIALS_FILE", ROOT / "secrets" / "google_drive_credentials.json"))
TOKEN_FILE = Path(os.getenv("GOOGLE_DRIVE_TOKEN_FILE", ROOT / "secrets" / "google_drive_token.json"))
DRIVE_CACHE = ROOT / "cache" / "google_drive"

IMAGE_MIMES = {
    "image/jpeg", "image/png", "image/webp", "image/heic", "image/tiff"
}
VIDEO_PREFIX = "video/"


def extract_folder_id(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError("Brak linku lub ID folderu Google Drive")
    if value == "root":
        return value
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", value):
        return value
    match = re.search(r"/folders/([A-Za-z0-9_-]+)", value)
    if match:
        return match.group(1)
    match = re.search(r"[?&]id=([A-Za-z0-9_-]+)", value)
    if match:
        return match.group(1)
    raise ValueError("Nie rozpoznaję linku do folderu Google Drive")

def _deps():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
    return Request, Credentials, InstalledAppFlow, build, MediaFileUpload, MediaIoBaseDownload

def _credentials(interactive: bool = False):
    Request, Credentials, InstalledAppFlow, *_ = _deps()
    creds = None
    if TOKEN_FILE.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        except Exception:
            creds = None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    if (not creds or not creds.valid) and interactive:
        if not CREDENTIALS_FILE.exists():
            raise RuntimeError(f"Brak {CREDENTIALS_FILE.name}. Pobierz OAuth Desktop credentials z Google Cloud.")
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True, prompt="consent")
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds

def authorize() -> dict[str, Any]:
    creds = _credentials(interactive=True)
    return {"ok": bool(creds and creds.valid), "detail": "Google Drive autoryzowany"}

def service():
    *_, build, _, _ = _deps()
    creds = _credentials(False)
    if not creds or not creds.valid:
        raise RuntimeError("Google Drive nie jest autoryzowany")
    return build("drive", "v3", credentials=creds, cache_discovery=False)

def status(test: bool = False) -> IntegrationStatus:
    configured = CREDENTIALS_FILE.exists()
    token_exists = TOKEN_FILE.exists()
    connected = False
    detail = "Brak credentials JSON"
    if configured and not token_exists:
        detail = "Credentials gotowe, wymagana autoryzacja"
    if token_exists:
        try:
            creds = _credentials(False)
            connected = bool(creds and creds.valid)
            detail = "Token OAuth gotowy" if connected else "Token OAuth wymaga ponownej autoryzacji"
            if test and connected:
                service().files().list(pageSize=1, fields="files(id,name)").execute()
                detail = "Połączenie z Drive działa"
        except Exception as exc:
            detail = str(exc)
    return IntegrationStatus(
        "google_drive", "Google Drive", configured, connected, detail,
        ["indeksowanie istniejących zdjęć", "podglądy on demand", "upload masterów"]
    )

def upload_file(local_path: str, folder_id: str | None = None, name: str | None = None) -> dict[str, Any]:
    *_, MediaFileUpload, _ = _deps()
    svc = service()
    path = Path(local_path)
    body: dict[str, Any] = {"name": name or path.name}
    if folder_id:
        body["parents"] = [folder_id]
    media = MediaFileUpload(str(path), resumable=True)
    return svc.files().create(body=body, media_body=media, fields="id,name,webViewLink,webContentLink").execute()

def _list_children(folder_id: str) -> list[dict[str, Any]]:
    svc = service()
    result: list[dict[str, Any]] = []
    page_token = None
    while True:
        response = svc.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            spaces="drive",
            pageSize=1000,
            pageToken=page_token,
            fields="nextPageToken,files(id,name,mimeType,md5Checksum,size,modifiedTime,parents,thumbnailLink,webViewLink,imageMediaMetadata(width,height),videoMediaMetadata(width,height,durationMillis))",
        ).execute()
        result.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return result

def list_media_recursive(folder_id: str, max_files: int = 20000) -> list[dict[str, Any]]:
    media: list[dict[str, Any]] = []
    stack = [folder_id]
    seen = set()
    while stack and len(media) < max_files:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        for item in _list_children(current):
            mime = item.get("mimeType", "")
            if mime == "application/vnd.google-apps.folder":
                stack.append(item["id"])
            elif mime in IMAGE_MIMES or mime.startswith(VIDEO_PREFIX):
                media.append(item)
                if len(media) >= max_files:
                    break
    return media

def download_file(file_id: str, destination: Path | None = None) -> Path:
    *_, MediaIoBaseDownload = _deps()
    svc = service()
    meta = svc.files().get(fileId=file_id, fields="id,name,mimeType,modifiedTime").execute()
    DRIVE_CACHE.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "._- " else "_" for c in meta.get("name", file_id))
    target = destination or DRIVE_CACHE / f"{file_id}_{safe_name}"
    if target.exists():
        return target
    request = svc.files().get_media(fileId=file_id)
    with target.open("wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    return target


def thumbnail_file(file_id: str) -> Path:
    import httpx
    creds = _credentials(False)
    if not creds or not creds.valid:
        raise RuntimeError("Google Drive nie jest autoryzowany")
    svc = service()
    meta = svc.files().get(fileId=file_id, fields="id,name,thumbnailLink,mimeType").execute()
    link = meta.get("thumbnailLink")
    if not link:
        return download_file(file_id)
    thumb_dir = DRIVE_CACHE / "thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    target = thumb_dir / f"{file_id}.jpg"
    if target.exists():
        return target
    response = httpx.get(link, headers={"Authorization": f"Bearer {creds.token}"}, timeout=30, follow_redirects=True)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target
