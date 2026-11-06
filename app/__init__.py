"""Content OS application package initialization.

Database and provider adapters inspect environment variables during import,
so load the project .env before importing app.main or other app modules.
"""

from pathlib import Path

from .env_bootstrap import load_project_env

load_project_env(Path(__file__).resolve().parent.parent)
