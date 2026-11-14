#!/usr/bin/env bash
set -euo pipefail

export PYTHONPATH="${PYTHONPATH:-.}"
export DATABASE_URL="${DATABASE_URL:-sqlite:///./codex_preview.db}"
export CONTENT_OS_AUTONOMY_ENABLED="false"
export CONTENT_OS_PIPELINE_WORKER_ENABLED="false"
export CONTENT_OS_AUTOPUBLISH_ENABLED="false"
export CONTENT_OS_BACKGROUND_INDEX_ENABLED="false"
export CONTENT_OS_MASTER_ARCHIVE_ENABLED="false"
export CONTENT_OS_DEMO_FIXTURES_ENABLED="true"
export CONTENT_OS_FAKE_PROVIDER_ENABLED="true"
export CONTENT_OS_FAKE_USER_ID="preview_user"
export CONTENT_OS_FAKE_WORKSPACE_ID="preview_workspace"

HOST="${CONTENT_OS_PREVIEW_HOST:-0.0.0.0}"
PORT="${PORT:-8000}"

echo "Starting Content OS preview on http://${HOST}:${PORT}"
exec python -m uvicorn app.main:app --host "$HOST" --port "$PORT"
