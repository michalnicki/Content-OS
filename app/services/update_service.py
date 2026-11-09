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
        update_available = False
        if remote_sha and local_sha != remote_sha:
            try:
                _git("merge-base", "--is-ancestor", local_sha, remote_sha)
                update_available = True
            except RuntimeError:
                update_available = False
        branch_match = current_branch == branch
        can_apply = branch_match and not dirty and bool(remote_sha) and update_available
        return {
            **cfg,
            "supported": True,
            "current_branch": current_branch,
            "branch_match": branch_match,
            "dirty": dirty,
            "local_sha": local_sha,
            "remote_sha": remote_sha,
            "update_available": update_available,
            "can_apply": can_apply,
            "progress": progress,
        }
    except Exception as exc:
        return {
            **cfg,
            "supported": True,
            "current_branch": "",
            "branch_match": False,
            "dirty": False,
            "local_sha": "",
            "remote_sha": "",
            "update_available": False,
            "can_apply": False,
            "progress": progress,
            "error": str(exc),
        }


def launch_update() -> dict[str, Any]:
    """Apply a fast-forward update synchronously.

    Uvicorn may reload the app while this request is in flight. The frontend
    therefore captures remote_sha before calling this endpoint and treats a
    temporary connection drop as expected while it waits for that SHA.
    """
    snapshot = status(refresh_remote=True)
    if snapshot.get("error"):
        raise RuntimeError(snapshot["error"])
    if snapshot.get("dirty"):
        raise RuntimeError(
            "Repozytorium ma lokalne zmiany. Automatyczna aktualizacja została zatrzymana, żeby niczego nie nadpisać."
        )
    if not snapshot.get("branch_match"):
        raise RuntimeError(
            f"Automatyczna aktualizacja działa tylko na branchu {snapshot.get('branch')}. "
            f"Aktualny branch: {snapshot.get('current_branch') or 'nieznany'}."
        )
    if not snapshot.get("update_available"):
        return {
            "started": False,
            "completed": True,
            "message": "Content OS jest już aktualny.",
            "status": snapshot,
        }

    before_sha = snapshot["local_sha"]
    target_sha = snapshot["remote_sha"]
    branch = snapshot["branch"]
    try:
        changed = _git("diff", "--name-only", before_sha, target_sha)
        dependencies_changed = "requirements.txt" in {line.strip() for line in changed.splitlines() if line.strip()}
    except Exception:
        dependencies_changed = False

    _write_progress({
        "state": "updating",
        "message": "Aktualizuję Content OS do " + target_sha[:7] + "...",
        "before_sha": before_sha,
        "target_sha": target_sha,
    })

    try:
        pull_output = _git("pull", "--ff-only", "origin", branch, timeout=120)
        after_sha = _git("rev-parse", "HEAD")
        if after_sha != target_sha:
            raise RuntimeError(
                f"Git zakończył aktualizację na {after_sha[:7]}, ale oczekiwano {target_sha[:7]}."
            )
        _write_progress({
            "state": "complete",
            "message": "Content OS zaktualizowany do " + after_sha[:7] + ".",
            "before_sha": before_sha,
            "target_sha": target_sha,
            "sha": after_sha,
            "dependencies_changed": dependencies_changed,
        })
        return {
            "started": True,
            "completed": True,
            "message": "Content OS zaktualizowany.",
            "before_sha": before_sha,
            "after_sha": after_sha,
            "target_sha": target_sha,
            "dependencies_changed": dependencies_changed,
            "git_output": pull_output[-1500:],
        }
    except Exception as exc:
        _write_progress({
            "state": "error",
            "message": str(exc),
            "before_sha": before_sha,
            "target_sha": target_sha,
        })
        raise RuntimeError(f"Aktualizacja nie powiodła się: {exc}") from exc
