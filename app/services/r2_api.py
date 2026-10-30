from __future__ import annotations
import os
from pathlib import Path
from typing import Any
from .integration_base import IntegrationStatus


def _cfg():
    return {
        "account_id": os.getenv("R2_ACCOUNT_ID", "").strip(),
        "access_key": os.getenv("R2_ACCESS_KEY_ID", "").strip(),
        "secret_key": os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
        "bucket": os.getenv("R2_BUCKET", "").strip(),
        "public_base": os.getenv("R2_PUBLIC_BASE_URL", "").strip().rstrip("/"),
    }


def client():
    import boto3
    c = _cfg()
    missing = [k for k in ("account_id", "access_key", "secret_key", "bucket") if not c[k]]
    if missing:
        raise RuntimeError("Brak konfiguracji R2: " + ", ".join(missing))
    return boto3.client(
        "s3",
        endpoint_url=f"https://{c['account_id']}.r2.cloudflarestorage.com",
        aws_access_key_id=c["access_key"],
        aws_secret_access_key=c["secret_key"],
        region_name="auto",
    )


def status(test: bool = False) -> IntegrationStatus:
    c = _cfg()
    configured = all(c[k] for k in ("account_id", "access_key", "secret_key", "bucket"))
    connected = False
    detail = "Uzupełnij dane R2"
    if configured:
        detail = "Konfiguracja gotowa"
        if test:
            try:
                client().head_bucket(Bucket=c["bucket"])
                connected = True
                detail = "Bucket R2 dostępny"
            except Exception as exc:
                detail = str(exc)
    return IntegrationStatus("r2", "Cloudflare R2", configured, connected, detail,
                             ["publishing cache", "S3 upload", "presigned URLs"])


def upload(local_path: str, key: str, content_type: str | None = None) -> str:
    c = _cfg(); cli = client()
    extra = {"ContentType": content_type} if content_type else {}
    cli.upload_file(str(Path(local_path)), c["bucket"], key, ExtraArgs=extra)
    if c["public_base"]:
        return f"{c['public_base']}/{key}"
    return presigned_get(key)


def presigned_get(key: str, expires: int = 3600) -> str:
    c = _cfg()
    return client().generate_presigned_url("get_object", Params={"Bucket": c["bucket"], "Key": key}, ExpiresIn=expires)
