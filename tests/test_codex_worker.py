"""Isolated unit tests: never invoke actual Codex, GitHub or git network."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest

MODULE = Path(__file__).resolve().parents[1] / "scripts/codex_worker.py"
spec = importlib.util.spec_from_file_location("local_codex_worker", MODULE)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


def issue(n=181, approved=True):
    return {"number": n, "title": "Worker & CI", "body": "Do the approved task",
            "state": "OPEN", "labels": [{"name": w.LABEL if approved else "pending"}]}


def test_approval_is_explicit():
    assert w.eligible(issue())
    assert not w.eligible(issue(approved=False))
    assert not w.eligible({**issue(), "state": "CLOSED"})
    assert w.branch_for(issue()) == "codex/issue-181-worker-ci"


def test_dry_run_never_mutates_or_calls_codex(tmp_path):
    state = {"issues": {}, "usage": {}}
    with patch.object(w, "make_worktree", side_effect=AssertionError("must not edit")), \
         patch.object(w, "codex_call", side_effect=AssertionError("must not spend")):
        output = w.process(tmp_path, state, [issue()], tmp_path / "logs", False, 300)
    assert output.startswith("DRY RUN:")
    assert not state["issues"]
    assert not (tmp_path / ".runtime").exists()


def test_interrupted_task_is_fail_closed(tmp_path):
    state = {"issues": {"181": {"status": "RUNNING"}}, "usage": {}}
    with patch.object(w, "make_worktree", side_effect=AssertionError("must not edit")):
        assert "INTERRUPTED" in w.process(tmp_path, state, [issue()], tmp_path, True, 300)


def test_state_write_is_atomic_and_restorable(tmp_path):
    path = tmp_path / "state.json"
    data = {"issues": {"181": {"status": "WAITING_CI", "pr": "https://example.com/pr/2"}},
            "usage": {"2026-11-14": 1}}
    w.save_state(path, data)
    assert w.load_state(path) == data
    assert not list(tmp_path.glob("worker-*.json"))


def test_lock_prevents_duplicate_processes(tmp_path):
    path = tmp_path / "worker.lock"
    with w.exclusive_lock(path):
        with pytest.raises(w.WorkerError, match="already running"):
            with w.exclusive_lock(path):
                pass
    with w.exclusive_lock(path):
        pass


def test_clean_environment_drops_secrets(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "private")
    monkeypatch.setenv("OPENAI_API_KEY", "paid")
    monkeypatch.setenv("CONTENT_OS_DATABASE_URL", "private-db")
    environment = w.clean_codex_environment()
    assert "GROQ_API_KEY" not in environment
    assert "OPENAI_API_KEY" not in environment
    assert "CONTENT_OS_DATABASE_URL" not in environment


def test_ci_states(tmp_path):
    for checks, expected in [([], "WAITING_CI"),
                             ([{"bucket": "pending"}], "WAITING_CI"),
                             ([{"bucket": "pass"}], "READY_FOR_MANUAL_REVIEW"),
                             ([{"bucket": "fail"}], "CI_FAILED"),
                             ([{"bucket": "cancel"}], "BLOCKED")]:
        item = {"pr": "https://example.com"}
        with patch.object(w, "gh", return_value=checks):
            w.update_ci(tmp_path, item)
        assert item["status"] == expected


def test_ci_retries_are_bounded(tmp_path):
    state = {"issues": {"181": {"status": "CI_FAILED", "attempts": 2,
                                "pr": "https://example.com", "branch": "branch"}},
             "usage": {}}
    with patch.object(w, "gh", return_value=[{"bucket": "fail"}]), \
         patch.object(w, "codex_call", side_effect=AssertionError("must not spend")):
        output = w.process(tmp_path, state, [issue()], tmp_path, True, 300)
    assert "BLOCKED" in output


def test_budget_cap():
    state = {"usage": {w.today(): w.MAX_MODEL_CALLS_PER_DAY}}
    assert not w.budget_available(state)
    state["usage"][w.today()] -= 1
    assert w.budget_available(state)


def test_branch_worktree_must_not_replace_existing(tmp_path):
    repo = tmp_path / "Content-OS"
    repo.mkdir()
    expected = tmp_path / "Content-OS-codex-issue-181"
    expected.mkdir()
    with pytest.raises(w.WorkerError, match="exists"):
        w.make_worktree(repo, issue(), w.branch_for(issue()))
