from __future__ import annotations

import os

from app.env_bootstrap import load_project_env


def test_loads_project_env_from_root_even_when_working_directory_differs(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    root = tmp_path / "content-os"
    root.mkdir()
    (root / ".env").write_text(
        "CONTENT_OS_TEST_ENV_BOOTSTRAP=from-project-env\n", encoding="utf-8"
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    monkeypatch.delenv("CONTENT_OS_TEST_ENV_BOOTSTRAP", raising=False)

    load_project_env(root)

    assert os.environ["CONTENT_OS_TEST_ENV_BOOTSTRAP"] == "from-project-env"


def test_real_environment_takes_precedence_over_project_env(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    (tmp_path / ".env").write_text(
        "CONTENT_OS_TEST_ENV_BOOTSTRAP=from-project-env\n", encoding="utf-8"
    )
    monkeypatch.setenv("CONTENT_OS_TEST_ENV_BOOTSTRAP", "from-shell")

    load_project_env(tmp_path)

    assert os.environ["CONTENT_OS_TEST_ENV_BOOTSTRAP"] == "from-shell"
