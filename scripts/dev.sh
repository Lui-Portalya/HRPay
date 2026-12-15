#!/usr/bin/env bash
# Starts API + web (and nothing else) in a tmux session named "hrpay". Falls back to instructions.
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v tmux >/dev/null; then
  echo "tmux not found. Run in two shells:  make api   and   make web"; exit 1
fi
tmux kill-session -t hrpay 2>/dev/null || true
tmux new-session -d -s hrpay -n api "make api"
tmux new-window -t hrpay -n web "make web"
echo "Started. Attach with: tmux attach -t hrpay   (API :8000, web :3000)"
echo "Stop with: tmux kill-session -t hrpay"
