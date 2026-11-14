import os

import run


def test_load_environment_reads_repo_env(monkeypatch, tmp_path):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.setattr(run, "BASE_DIR", tmp_path)
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    (tmp_path / ".env").write_text("BRAVE_SEARCH_API_KEY=from-dotenv\n", encoding="utf-8")

    run.load_environment()

    assert os.getenv("BRAVE_SEARCH_API_KEY") == "from-dotenv"


def test_load_environment_does_not_override_explicit_env(monkeypatch, tmp_path):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.setattr(run, "BASE_DIR", tmp_path)
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "from-shell")
    (tmp_path / ".env").write_text("BRAVE_SEARCH_API_KEY=from-dotenv\n", encoding="utf-8")

    run.load_environment()

    assert os.getenv("BRAVE_SEARCH_API_KEY") == "from-shell"
