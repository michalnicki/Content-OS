#!/usr/bin/env bash
set -euo pipefail

export PYTHONPATH="${PYTHONPATH:-.}"

content_os_check_tmp_dir=""
cleanup_content_os_check_tmp_dir() {
  local exit_code=$?
  if [[ -n "$content_os_check_tmp_dir" ]]; then
    CONTENT_OS_CHECK_TEMP_DIR="$content_os_check_tmp_dir" python -c '
import os
import tempfile
from pathlib import Path

temp_root = Path(tempfile.gettempdir()).resolve()
target = Path(os.environ["CONTENT_OS_CHECK_TEMP_DIR"]).resolve()
if target.parent != temp_root or not target.name.startswith("content-os-codex-check-"):
    raise SystemExit("Refusing to clean an unexpected test temp directory.")
database = target / "codex_check.db"
for path in (database, Path(f"{database}-journal"), Path(f"{database}-wal"), Path(f"{database}-shm")):
    try:
        path.unlink()
    except FileNotFoundError:
        pass
try:
    target.rmdir()
except OSError as exc:
    if target.exists():
        raise SystemExit(f"Temporary test directory was not empty after database cleanup: {target}") from exc
' || exit_code=1
  fi
  exit "$exit_code"
}

if [[ -z "${DATABASE_URL:-}" ]]; then
  content_os_check_tmp_dir="$(python -c 'import tempfile; from pathlib import Path; print(Path(tempfile.mkdtemp(prefix="content-os-codex-check-")).resolve())')"
  export CONTENT_OS_CHECK_TEMP_DIR="$content_os_check_tmp_dir"
  trap cleanup_content_os_check_tmp_dir EXIT
  export DATABASE_URL="$(python -c 'import os; from pathlib import Path; print("sqlite:///" + (Path(os.environ["CONTENT_OS_CHECK_TEMP_DIR"]) / "codex_check.db").as_posix())')"
  printf "Using disposable SQLite database: %s\n" "$DATABASE_URL"
else
  export DATABASE_URL
  printf "Using explicitly configured DATABASE_URL (preserved; no cleanup).\n"
fi

export CONTENT_OS_AUTONOMY_ENABLED="false"
export CONTENT_OS_AUTOPUBLISH_ENABLED="false"
export CONTENT_OS_FAKE_PROVIDER_ENABLED="true"
export CONTENT_OS_DEMO_FIXTURES_ENABLED="false"
# Keep workstation credentials and optional local services out of test runs.
# Tests that exercise dotenv behavior explicitly clear this guard themselves.
export PYTHON_DOTENV_DISABLED="true"
export CONTENT_OS_PLANNER_MODEL=""
export CONTENT_OS_BACKGROUND_INDEX_ENABLED="false"
export CONTENT_OS_PIPELINE_WORKER_ENABLED="false"
export CONTENT_OS_MASTER_ARCHIVE_ENABLED="false"
export ADS_EXTERNAL_WRITES_ENABLED="false"

python -m compileall -q app

for file in app/static/app.js app/static/review.js app/static/visuals.js app/static/drive-library.js app/static/quality-library.js app/static/first-use.js app/static/production.js app/static/identities.js app/static/ui-interactions.js app/static/command-center.js; do
  node --check "$file"
done

python -m unittest discover -s tests -p "test_*.py"
python -m pytest -q tests -k "not browser"

echo "Content OS code checks passed."
