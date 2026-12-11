#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ ! -x .venv/bin/python || ! -f frontend/dist/index.html ]]; then
  ./install.sh
fi
exec .venv/bin/python -m ascend.cli "$@"
