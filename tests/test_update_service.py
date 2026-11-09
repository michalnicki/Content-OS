from app.services import update_service


def test_status_distinguishes_git_head_from_running_backend(monkeypatch):
    monkeypatch.setattr(update_service, "RUNTIME_SHA", "runtime-old")
    monkeypatch.setattr(update_service, "settings", lambda: {
        "auto_update_on_start": True,
        "background_auto_update": False,
        "branch": "dev",
    })
    monkeypatch.setattr(update_service, "_read_progress", lambda: {})
    values = {
        ("branch", "--show-current"): "dev",
        ("status", "--porcelain", "--untracked-files=no"): "",
        ("rev-parse", "HEAD"): "disk-new",
        ("rev-parse", "origin/dev"): "disk-new",
    }

    def fake_git(*args, timeout=20):
        return values[args]

    monkeypatch.setattr(update_service, "_git", fake_git)

    result = update_service.status(refresh_remote=False)

    assert result["local_sha"] == "disk-new"
    assert result["runtime_sha"] == "runtime-old"
    assert result["update_available"] is False


def test_apply_update_forces_backend_reload_after_verified_fast_forward(monkeypatch):
    monkeypatch.setattr(update_service, "RUNTIME_SHA", "oldsha")
    monkeypatch.setattr(update_service, "status", lambda refresh_remote=False: {
        "branch": "dev",
        "current_branch": "dev",
        "branch_match": True,
        "dirty": False,
        "local_sha": "oldsha",
        "runtime_sha": "oldsha",
        "remote_sha": "newsha",
        "update_available": True,
        "can_apply": True,
    })

    calls = []
    progress = []

    def fake_git(*args, timeout=20):
        calls.append(args)
        if args == ("diff", "--name-only", "oldsha", "newsha"):
            return "app/main.py"
        if args == ("pull", "--ff-only", "origin", "dev"):
            return "Updating oldsha..newsha"
        if args == ("rev-parse", "HEAD"):
            return "newsha"
        raise AssertionError(args)

    monkeypatch.setattr(update_service, "_git", fake_git)
    monkeypatch.setattr(update_service, "_write_progress", lambda payload: progress.append(payload))
    touched = []
    monkeypatch.setattr(update_service.os, "utime", lambda path, times: touched.append(path))

    result = update_service.launch_update()

    assert result["after_sha"] == "newsha"
    assert touched == [update_service.ROOT / "app" / "main.py"]
    assert progress[-1]["state"] == "complete"
    assert progress[-1]["sha"] == "newsha"


def test_status_ignores_untracked_files_but_reports_tracked_blockers(monkeypatch):
    monkeypatch.setattr(update_service, "RUNTIME_SHA", "oldsha")
    monkeypatch.setattr(update_service, "settings", lambda: {
        "auto_update_on_start": True,
        "background_auto_update": False,
        "branch": "dev",
    })
    monkeypatch.setattr(update_service, "_read_progress", lambda: {})

    values = {
        ("branch", "--show-current"): "dev",
        ("status", "--porcelain", "--untracked-files=no"): " M app/main.py",
        ("rev-parse", "HEAD"): "oldsha",
        ("rev-parse", "origin/dev"): "newsha",
        ("merge-base", "--is-ancestor", "oldsha", "newsha"): "",
    }

    def fake_git(*args, timeout=20):
        return values[args]

    monkeypatch.setattr(update_service, "_git", fake_git)

    result = update_service.status(refresh_remote=False)

    assert result["dirty"] is True
    assert result["dirty_files"] == ["app/main.py"]
    assert result["can_apply"] is False
    assert result["blockers"][0]["code"] == "tracked_changes"
    assert result["blockers"][0]["files"] == ["app/main.py"]


def test_status_can_apply_when_only_untracked_files_exist(monkeypatch):
    monkeypatch.setattr(update_service, "RUNTIME_SHA", "oldsha")
    monkeypatch.setattr(update_service, "settings", lambda: {
        "auto_update_on_start": True,
        "background_auto_update": False,
        "branch": "dev",
    })
    monkeypatch.setattr(update_service, "_read_progress", lambda: {})

    values = {
        ("branch", "--show-current"): "dev",
        ("status", "--porcelain", "--untracked-files=no"): "",
        ("rev-parse", "HEAD"): "oldsha",
        ("rev-parse", "origin/dev"): "newsha",
        ("merge-base", "--is-ancestor", "oldsha", "newsha"): "",
    }

    def fake_git(*args, timeout=20):
        return values[args]

    monkeypatch.setattr(update_service, "_git", fake_git)

    result = update_service.status(refresh_remote=False)

    assert result["dirty"] is False
    assert result["dirty_files"] == []
    assert result["blockers"] == []
    assert result["can_apply"] is True
