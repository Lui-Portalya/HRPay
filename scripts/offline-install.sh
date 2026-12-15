#!/usr/bin/env bash
# Installs everything from ./vendor with no network. Run from the unpacked project root.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d vendor/wheels ] && [ -d vendor/npm-cache ] || { echo "vendor/ missing: unpack the bundle built by 'make bundle'"; exit 1; }
PY="${PYTHON:-python3.12}"

echo "==> Backend venv (offline)"
"$PY" -m venv backend/.venv
backend/.venv/bin/pip install --no-index --find-links vendor/wheels -r backend/requirements.lock

echo "==> Frontend deps (offline npm cache)"
( cd frontend && npm ci --offline --no-audit --no-fund --cache ../vendor/npm-cache )

echo "==> Done. Next: scripts/verify-env.sh, then 'make ci'"
