#!/usr/bin/env bash
# Akademik Ajan Ofisi'ni başlatır: http://localhost:8000
cd "$(dirname "$0")"
[ -f .env ] && set -a && . ./.env && set +a
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
( sleep 2; command -v open >/dev/null && open http://127.0.0.1:${PORT:-8000} || xdg-open http://127.0.0.1:${PORT:-8000} ) >/dev/null 2>&1 &
exec uvicorn backend.server:app --host 127.0.0.1 --port "${PORT:-8000}"
