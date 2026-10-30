from __future__ import annotations
import os
from pathlib import Path
from typing import Any
from .integration_base import IntegrationStatus

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
ROOT = Path(__file__).resolve().parents[2]
CREDENTIALS_FILE = Path(os.getenv("GOOGLE_DRIVE_CREDENTIALS_FILE", ROOT / "secrets" / "google_drive_credentials.json"))
TOKEN_FILE = Path(os.getenv("GOOGLE_DRIVE_TOKEN_FILE", ROOT / "secrets" / "google_drive_token.json"))


def _deps():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    return Request, Credentials, InstalledAppFlow, build, MediaFileUpload


def _credentials(interactive: bool = False):
    Request, Credentials, InstalledAppFlow, *_ = _deps()
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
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
    *_, build, _ = _deps()
    creds = _credentials(False)
    if not creds or not creds.valid:
        raise RuntimeError("Google Drive nie jest autoryzowany")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def status(test: bool = False) -> IntegrationStatus:
    configured = CREDENTIALS_FILE.exists()
    token = TOKEN_FILE.exists()
    connected = False
    detail = "Brak credentials JSON"
    if configured and not token:
        detail = "Credentials gotowe, wymagana autoryzacja"
    if token:
        try:
            creds = _credentials(False)
            connected = bool(creds and creds.valid)
            detail = "Token OAuth gotowy" if connected else "Token OAuth nieważny"
            if test and connected:
                service().files().list(pageSize=1, fields="files(id,name)").execute()
                detail = "Połączenie z Drive działa"
        except Exception as exc:
            detail = str(exc)
    return IntegrationStatus("google_drive", "Google Drive", configured, connected, detail,
                             ["master storage", "upload zaakceptowanych assetów", "archiwum"])


def upload_file(local_path: str, folder_id: str | None = None, name: str | None = None) -> dict[str, Any]:
    *_, MediaFileUpload = _deps()
    svc = service()
    path = Path(local_path)
    body: dict[str, Any] = {"name": name or path.name}
    if folder_id:
        body["parents"] = [folder_id]
    media = MediaFileUpload(str(path), resumable=True)
    return svc.files().create(body=body, media_body=media, fields="id,name,webViewLink,webContentLink").execute()
