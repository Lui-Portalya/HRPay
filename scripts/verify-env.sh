#!/usr/bin/env bash
# Verifies the machine can build/run/test HRPay. Safe to run offline. Exit code != 0 on a hard failure.
set -u
fail=0
ok()   { printf '  \033[32mOK\033[0m   %s\n' "$*"; }
warn() { printf '  \033[33mWARN\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31mFAIL\033[0m %s\n' "$*"; fail=1; }

echo "== Toolchain"
if command -v python3.12 >/dev/null; then ok "python3.12 $(python3.12 --version 2>&1 | cut -d' ' -f2)"; else bad "python3.12 not found (required)"; fi
if command -v node >/dev/null; then
  v=$(node -p 'process.versions.node.split(".")[0]'); [ "$v" -ge 22 ] && ok "node $(node -v)" || bad "node $(node -v): need >= 22"
else bad "node not found"; fi
command -v npm >/dev/null && ok "npm $(npm -v)" || bad "npm not found"
command -v git >/dev/null && ok "git" || warn "git not found"

echo "== Architecture / OS"
ok "$(uname -sm)"

echo "== Browser for Playwright e2e"
chrome=""
for c in google-chrome google-chrome-stable chromium chromium-browser "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then chrome="$c"; break; fi
done
[ -n "$chrome" ] && ok "Chrome found: $chrome" || warn "no system Chrome; set PLAYWRIGHT_BROWSER_CHANNEL= to use Playwright's bundled Chromium"

echo "== Databases (optional)"
command -v sqlite3 >/dev/null && ok "sqlite3 $(sqlite3 --version | cut -d' ' -f1)" || warn "sqlite3 CLI missing (Python's built-in sqlite3 is what matters)"
python3.12 -c 'import sqlite3;print("  OK   python sqlite", sqlite3.sqlite_version)' 2>/dev/null || bad "python sqlite3 module missing"
if command -v pg_ctl >/dev/null || command -v postgres >/dev/null; then ok "PostgreSQL binaries present"; else warn "PostgreSQL not found (only needed for pg-test / production)"; fi

echo "== Ports"
web_ports="3000 3100"  # dev, e2e
api_ports="8000 8100"  # dev, e2e
for p in $web_ports $api_ports; do
  if (command -v lsof >/dev/null && lsof -iTCP:$p -sTCP:LISTEN >/dev/null 2>&1); then warn "port $p already in use"; else ok "port $p free"; fi
done

echo "== Project"
[ -x backend/.venv/bin/python ] && ok "backend venv present" || warn "backend venv missing: run make setup (or make setup-offline)"
[ -d frontend/node_modules ] && ok "frontend node_modules present" || warn "frontend deps missing: run make setup (or make setup-offline)"

exit $fail
