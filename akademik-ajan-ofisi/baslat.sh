#!/usr/bin/env bash
# Akademik Ajan Ofisi'ni başlatır: http://localhost:8000
cd "$(dirname "$0")"
[ -f .env ] && set -a && . ./.env && set +a
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
exec uvicorn backend.server:app --host 0.0.0.0 --port "${PORT:-8000}"
