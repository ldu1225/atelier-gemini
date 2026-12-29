#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi
PORT="${PORT:-8088}"
HOST="${HOST:-0.0.0.0}"
echo "Starting Atelier Gemini on http://$(hostname):${PORT}/"
echo "Chrome Extension download: http://$(hostname):${PORT}/extension.zip"
exec "${VENV:-.venv}/bin/uvicorn" backend.main:app --host "$HOST" --port "$PORT"
