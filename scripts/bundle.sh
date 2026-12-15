#!/usr/bin/env bash
# Builds dist-bundle/hrpay-bundle.tar.gz: source + every dependency needed to install and run
# the tests on the offline Linux target (x86_64, CPython 3.12, Node 22) with NO network access.
#
# Override TARGET_PLATFORMS / NPM_OS / NPM_CPU if the target is not linux x86_64.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
OUT="$ROOT/dist-bundle"
VENDOR="$ROOT/vendor"
NPM_OS="${NPM_OS:-linux}"; NPM_CPU="${NPM_CPU:-x64}"
PLATFORMS="${TARGET_PLATFORMS:-manylinux_2_28_x86_64 manylinux_2_17_x86_64 manylinux2014_x86_64 manylinux_2_5_x86_64 manylinux1_x86_64 linux_x86_64}"

rm -rf "$VENDOR" "$OUT"; mkdir -p "$VENDOR/wheels" "$VENDOR/npm-cache" "$OUT"

echo "==> Python wheels for target (cp312, ${PLATFORMS%% *}...)"
plat_args=(); for p in $PLATFORMS; do plat_args+=(--platform "$p"); done
backend/.venv/bin/pip download -q -r backend/requirements.lock -d "$VENDOR/wheels" \
  "${plat_args[@]}" --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none \
  --only-binary=:all:
# pip itself/setuptools so `python -m venv` + pip can install fully offline
backend/.venv/bin/pip download -q pip setuptools wheel -d "$VENDOR/wheels" --only-binary=:all: --no-deps || true
backend/.venv/bin/pip download -q "psycopg[binary]>=3.2" -d "$VENDOR/wheels" "${plat_args[@]}" \
  --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none --only-binary=:all: || \
  echo "   (psycopg optional wheels not fetched; only needed for PostgreSQL)"

echo "==> npm cache for target (${NPM_OS}/${NPM_CPU})"
TMP="$(mktemp -d)"; cp frontend/package.json frontend/package-lock.json "$TMP/"
( cd "$TMP" && npm ci --ignore-scripts --no-audit --no-fund --os="$NPM_OS" --cpu="$NPM_CPU" --cache "$VENDOR/npm-cache" >/dev/null )
rm -rf "$TMP"

echo "==> Packaging"
tar --exclude='.venv' --exclude='node_modules' --exclude='.next' --exclude='.next-e2e' \
    --exclude='.data' --exclude='dist-bundle' --exclude='__pycache__' --exclude='.pytest_cache' \
    --exclude='.ruff_cache' --exclude='.mypy_cache' --exclude='test-results' --exclude='playwright-report' \
    --exclude='.env' --exclude='*.tsbuildinfo' --exclude='.git' \
    -czf "$OUT/hrpay-bundle.tar.gz" -C "$ROOT/.." "$(basename "$ROOT")"
( cd "$OUT" && shasum -a 256 hrpay-bundle.tar.gz > hrpay-bundle.tar.gz.sha256 )
du -h "$OUT/hrpay-bundle.tar.gz" | awk '{print "Bundle size: "$1}'
echo "Done: $OUT/hrpay-bundle.tar.gz  (see docs/offline-handoff.md)"
