#!/bin/bash
# Creates four tagged documents in the competition site only.
set -euo pipefail
cd "$(dirname "$0")/.."
export ORDOS_DATA="$PWD/var/review-qa" ORDOS_DESK_PORT=18786
mkdir -p "$ORDOS_DATA" docs/实测
if curl -sSf "http://127.0.0.1:$ORDOS_DESK_PORT/" >/dev/null 2>&1; then
    echo '回归测试端口已被占用'
    exit 1
fi
demo/garment-cad-mcp/.venv/bin/python -B -m services.desk >"$ORDOS_DATA/desk.log" 2>&1 &
qa=$!
trap 'kill "$qa" 2>/dev/null || true' EXIT
curl --retry 5 --retry-delay 1 --retry-connrefused -sf "http://127.0.0.1:$ORDOS_DESK_PORT/" >/dev/null
kill -0 "$qa"
node tests/review_e2e.mjs
