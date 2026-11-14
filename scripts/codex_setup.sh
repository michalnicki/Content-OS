#!/usr/bin/env bash
set -euo pipefail

python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
python -m playwright install --with-deps chromium

mkdir -p artifacts

echo "Content OS Codex environment ready."
