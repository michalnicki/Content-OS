"""Safe local updater for the Windows development installation.

The updater never overwrites a dirty working tree and never switches branches.
It is intentionally scoped to the configured integration branch (dev by default).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = ROOT / ".runtime"
STATUS_FILE = RUNTIME_DIR / "update_status.json"
ENV_FILE = ROOT / ".env"


def _env_file_values() -> dict[str, str]:
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for raw in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _setting(name: str, default: str = "") -> str:
    process = os.getenv(name, "").strip()
    if process:
        return process
    return _env_file_values().get(name, default).strip()


def _bool_setting(name: str, default: bool) -> bool:
    raw = _setting(name, "true" if default else "false").lower()
    return raw in {"1", "true", "yes", "on"}


def _git(*args: str, timeout: int = 20) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git command failed").strip()
        raise RuntimeError(detail)
    return result.stdout.strip()


def _write_env_value(name: str, value: str) -> None:
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines() if ENV_FILE.exists() else []
    prefix = f"{name}="
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith(prefix):
            lines[index] = f"{name}={value}"
            replaced = True
            break
    if not replaced:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"{name}={value}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[name] = value


def settings() -> dict[str, Any]:
    return {
        "auto_update_on_start": _bool_setting("CONTENT_OS_AUTO_UPDATE_ON_START", True),
        "background_auto_update": _bool_setting("CONTENT_OS_BACKGROUND_AUTO_UPDATE", False),
        "branch": _setting("CONTENT_OS_UPDATE_BRANCH", "dev") or "dev",
    }


def set_settings(*, auto_update_on_start: bool | None = None, background_auto_update: bool | None = None) -> dict[str, Any]:
    if auto_update_on_start is not None:
        _write_env_value(
            "CONTENT_OS_AUTO_UPDATE_ON_START",
            "true" if auto_update_on_start else "false",
        )
    if background_auto_update is not None:
        _write_env_value(
            "CONTENT_OS_BACKGROUND_AUTO_UPDATE",
            "true" if background_auto_update else "false",
        )
    return settings()


def _read_progress() -> dict[str, Any] | None:
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def status(*, refresh_remote: bool = False) -> dict[str, Any]:
    cfg = settings()
    branch = cfg["branch"]
    progress = _read_progress()
    try:
        current_branch = _git("branch", "--show-current")
        dirty_rows = _git("status", "--porcelain")
        dirty = bool(dirty_rows.strip())
        local_sha = _git("rev-parse", "HEAD")
        if refresh_remote:
            _git("fetch", "origin", branch, timeout=45)
        try:
            remote_sha = _git("rev-parse", f"origin/{branch}")
        except RuntimeError:
            remote_sha = ""
        update_available = bool(
            remote_sha
            and local_sha != remote_sha
            and _git("merge-base", "--is-ancestor", local_sha, remote_sha) == ""
        )
        branch_match = current_branch == branch
        can_apply = branch_match and not dirty and bool(remote_sha)
        return {
            **cfg,
            "supported": os.name == "nt",
            "current_branch": current_branch,
            "branch_match": branch_match,
            "dirty": dirty,
            "local_sha": local_sha,
            "remote_sha": remote_sha,
            "update_available": update_available,
            "can_apply": can_apply and os.name == "nt",
            "progress": progress or {},
        }
    except Exception as exc:
        return {
            **cfg,
            "supported": os.name == "nt",
            "current_branch": "",
            "branch_match": False,
            "dirty": False,
            "local_sha": "",
            "remote_sha": "",
            "update_available": False,
            "can_apply": False,
            "progress": progress or {},
            "error": str(exc),
        }


def launch_update() -> dict[str, Any]:
    snapshot = status(refresh_remote=True)
    if not snapshot.get("supported"):
        raise RuntimeError("Aktualizacja z interfejsu jest obecnie obsługiwana dla lokalnej instalacji Windows.")
    if snapshot.get("dirty"):
        raise RuntimeError("Repozytorium ma lokalne zmiany. Automatyczna aktualizacja została zatrzymana, żeby niczego nie nadpisać.")
    if not snapshot.get("branch_match"):
        raise RuntimeError(
            f"Automatyczna aktualizacja działa tylko na branchu {snapshot.get('branch')}. "
            f"Aktualny branch: {snapshot.get('current_branch') or 'nieznany'}."
        )
    if not snapshot.get("update_available"):
        return {"started": False, "message": "Content OS jest już aktualny.", "status": snapshot}

    script = ROOT / "update_windows_silent.ps1"
    if not script.exists():
        raise RuntimeError("Brakuje update_windows_silent.ps1. Wykonaj jeszcze jeden ręczny update.")

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Root",
            str(ROOT),
            "-Branch",
            str(snapshot["branch"]),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    return {"started": True, "message": "Aktualizacja uruchomiona.", "status": snapshot}
