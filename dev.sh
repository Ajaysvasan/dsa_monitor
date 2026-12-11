#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python || ! -d frontend/node_modules ]]; then ./install.sh; fi
(cd frontend && npm run build)
(cd frontend && exec ./node_modules/.bin/vite build --watch) &
watcher=$!
trap 'kill "$watcher" 2>/dev/null || true' EXIT
.venv/bin/python -m uvicorn ascend.api:app --host 127.0.0.1 --port 8765 --reload --reload-dir ascend
