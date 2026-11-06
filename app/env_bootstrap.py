"""Load Content OS local configuration before application modules read os.environ."""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv


def load_project_env(project_root: Path) -> None:
    """Read .env from the repository root, without overriding shell/deployment env."""
    load_dotenv(dotenv_path=project_root / ".env", override=False)
