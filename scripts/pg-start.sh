#!/usr/bin/env bash
# Project-local PostgreSQL: data in ./.data/pg, TCP port 54329 on localhost only, trust auth (dev only!).
set -euo pipefail
cd "$(dirname "$0")/.."
command -v pg_ctl >/dev/null || { echo "pg_ctl not on PATH (add PostgreSQL's bin dir)"; exit 1; }
PGDATA="$PWD/.data/pg"; PORT=54329
if [ ! -d "$PGDATA" ]; then
  mkdir -p .data
  initdb -D "$PGDATA" -U hrpay --auth=trust >/dev/null
fi
if pg_ctl -D "$PGDATA" status >/dev/null 2>&1; then echo "already running"; else
  pg_ctl -D "$PGDATA" -o "-p $PORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=$PGDATA" -l "$PGDATA/server.log" -w start
fi
for db in hrpay hrpay_test; do
  psql -h 127.0.0.1 -p $PORT -U hrpay -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 \
    || createdb -h 127.0.0.1 -p $PORT -U hrpay "$db"
done
echo "PostgreSQL ready: postgresql+psycopg://hrpay@127.0.0.1:$PORT/hrpay"
