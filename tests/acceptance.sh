#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset XMAX_API_KEY ORDOS_MEDIA_LIVE ORDOS_IMAGE_LIVE ORDOS_TRYON_LIVE ORDOS_DOUYIN_URL ORDOS_WECHAT_URL
py=demo/garment-cad-mcp/.venv/bin/python
# 排期断言按固定基准日复测；平时不设时以 ERP 当天为准。
# 复测期间把 ERP 里演示单据的日期拨到 12 月 12 日基线，结束（含中途失败）时拨回当天。
export ORDOS_ASOF=2026-12-12 ORDOS_KEEP_BASELINE=1
server=
cleanup() {
  [ -n "$server" ] && kill "$server" 2>/dev/null || true
  python3 -B scenarios/cashmere_factory/run.py --roll >/dev/null || echo "演示日期没有拨回当天，请手动运行 python3 scenarios/cashmere_factory/run.py --roll" >&2
}
trap cleanup EXIT
./scenarios/cashmere_factory/acceptance.sh
"$py" -B -m tests.integration
export ORDOS_PORT=18775 ORDOS_DESK_PORT=18776
export ORDOS_DATA="$(mktemp -d)"
./services/start.sh >/dev/null 2>&1 &
server=$!
for port in "$ORDOS_PORT" "$ORDOS_DESK_PORT"; do
  curl --retry 6 --retry-delay 1 --retry-connrefused -sf "http://127.0.0.1:$port/" >/dev/null
done
# 一张模拟询单，加一个入驻商户：试衣间从商户链接进，组织者台按商户分开数。
export ORDOS_TEST_MERCHANT="$(python3 -B -c 'from services.store import inquiry,enroll;inquiry(dict(id="c01a"*8,note="模拟 RFQ-01",kind="批发",counts=[40,80,40,20,40,20]));print(enroll("回归商户",["C01","C02"])["code"])')"
# 另一个商户没选主款，只选了驼色开衫：试衣间不能再摆主款的模特图。
export ORDOS_TEST_MERCHANT_SIDE="$(python3 -B -c 'from services.store import enroll;print(enroll("回归副款商户",["C03"])["code"])')"
node tests/shop.mjs
# 商品上架：组织者台贴分享文字上架，试衣间出两个店铺码，扫码页复制口令，下架后不再摆。
node tests/listing.mjs
# DIY 定制的服务端：对话和出图都用假数据，不联网、不花额度。
"$py" -B -m tests.diy
node tests/desk.mjs
node tests/studio.mjs
node tests/content.mjs
node demo/xmax/material.mjs f471e9c03726 demo/xmax/input.mp4
../erpnext-lab/lab.sh run "$PWD/tests/review_probe.py" c01-ordos-7b29.lab.localhost
python3 -B -m tests.feedback
python3 -B -m tests.library
