"""Safe local updater for the Windows development installation.

The updater never overwrites a dirty working tree and never switches branches.
It is intentionally scoped to the configured integration branch (dev by default).
"""
from __future__ import annotations

import json
import os
import subprocess
import shutil
import ctypes
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = ROOT / ".runtime"
STATUS_FILE = RUNTIME_DIR / "update_status.json"
LOG_FILE = RUNTIME_DIR / "update.log"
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


def _write_progress(payload: dict[str, Any]) -> None:
    from datetime import datetime, timezone
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    data = {**payload, "updated_at": datetime.now(timezone.utc).isoformat()}
    STATUS_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _log_tail(limit: int = 4000) -> str:
    try:
        text = LOG_FILE.read_text(encoding="utf-8", errors="replace")
        return text[-limit:]
    except Exception:
        return ""


def _process_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _powershell_executable() -> str:
    found = shutil.which("powershell.exe") or shutil.which("powershell")
    if found:
        return found
    system_root = os.getenv("SystemRoot", r"C:\Windows")
    candidate = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError("Nie znaleziono powershell.exe potrzebnego do aktualizacji Content OS.")


def _read_progress() -> dict[str, Any] | None:
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def status(*, refresh_remote: bool = False) -> dict[str, Any]:
    cfg = settings()
    branch = cfg["branch"]
    progress = _read_progress() or {}
    pid = int(progress.get("pid") or 0) if str(progress.get("pid") or "").isdigit() else 0
    process_alive = _process_alive(pid)
    if progress.get("state") in {"launching", "checking", "fetching", "updating", "dependencies"} and pid and not process_alive:
        progress = {
            **progress,
            "state": "error",
            "message": "Proces aktualizatora zakończył się przed ukończeniem aktualizacji.",
        }
        _write_progress(progress)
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
            "progress": progress,
            "updater_pid": pid or None,
            "updater_running": process_alive,
            "log_tail": _log_tail() if progress.get("state") == "error" else "",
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
            "progress": progress,
            "updater_pid": pid or None,
            "updater_running": process_alive,
            "log_tail": _log_tail(),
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
    LOG_FILE.write_text("", encoding="utf-8")
    _write_progress({
        "state": "launching",
        "message": "Uruchamiam aktualizator...",
        "target_sha": snapshot.get("remote_sha", ""),
    })
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    powershell = _powershell_executable()
    log_handle = LOG_FILE.open("a", encoding="utf-8")
    try:
        process = subprocess.Popen(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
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
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )
    except Exception as exc:
        log_handle.close()
        _write_progress({"state": "error", "message": f"Nie udało się uruchomić aktualizatora: {exc}"})
        raise RuntimeError(f"Nie udało się uruchomić aktualizatora: {exc}") from exc
    finally:
        try:
            log_handle.close()
        except Exception:
            pass
    _write_progress({
        "state": "launching",
        "message": "Aktualizator został uruchomiony.",
        "pid": process.pid,
        "target_sha": snapshot.get("remote_sha", ""),
    })
    return {
        "started": True,
        "message": "Aktualizator został uruchomiony.",
        "pid": process.pid,
        "status": {**snapshot, "progress": _read_progress() or {}},
    }
