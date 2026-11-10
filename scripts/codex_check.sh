#!/usr/bin/env bash
set -euo pipefail

export PYTHONPATH="${PYTHONPATH:-.}"
export DATABASE_URL="${DATABASE_URL:-sqlite:///./codex_check.db}"
export CONTENT_OS_AUTONOMY_ENABLED="false"
export CONTENT_OS_AUTOPUBLISH_ENABLED="false"
export CONTENT_OS_FAKE_PROVIDER_ENABLED="true"

python -m compileall -q app

for file in app/static/app.js app/static/review.js app/static/visuals.js app/static/drive-library.js app/static/quality-library.js app/static/first-use.js app/static/production.js app/static/identities.js app/static/ui-interactions.js app/static/command-center.js; do
  node --check "$file"
done

python -m unittest discover -s tests -p "test_*.py"
python -m pytest -q tests -k "not browser"

echo "Content OS code checks passed."
