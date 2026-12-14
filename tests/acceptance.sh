#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset XMAX_API_KEY ORDOS_MEDIA_LIVE ORDOS_IMAGE_LIVE ORDOS_TRYON_LIVE ORDOS_DOUYIN_URL ORDOS_WECHAT_URL
py=demo/garment-cad-mcp/.venv/bin/python
# 排期断言按固定基准日复测；平时不设时以 ERP 当天为准。
export ORDOS_ASOF=2026-12-12
./scenarios/cashmere_factory/acceptance.sh
"$py" -B -m tests.integration
export ORDOS_PORT=18775 ORDOS_DESK_PORT=18776
export ORDOS_DATA="$(mktemp -d)"
./services/start.sh >/dev/null 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for port in "$ORDOS_PORT" "$ORDOS_DESK_PORT"; do
  curl --retry 6 --retry-delay 1 --retry-connrefused -sf "http://127.0.0.1:$port/" >/dev/null
done
python3 -B -c 'from services.store import inquiry;inquiry(dict(id="c01a"*8,note="模拟 RFQ-01",kind="批发",counts=[40,80,40,20,40,20]))'
node tests/shop.mjs
node tests/desk.mjs
node tests/studio.mjs
node tests/content.mjs
node demo/xmax/material.mjs f471e9c03726 demo/xmax/input.mp4
../erpnext-lab/lab.sh run "$PWD/tests/review_probe.py" c01-ordos-7b29.lab.localhost
python3 -B -m tests.feedback
