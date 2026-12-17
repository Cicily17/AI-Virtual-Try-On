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
# 一张模拟询单，加一个入驻商户和它名下的一张：试衣间从商户链接进，组织者台按商户分开数。
export ORDOS_TEST_MERCHANT="$(python3 -B -c 'from services.store import inquiry,enroll;inquiry(dict(id="c01a"*8,note="模拟 RFQ-01",kind="批发",counts=[40,80,40,20,40,20]));who=enroll("回归商户",["C01","C02"])["code"];inquiry(dict(id="c02b"*8,note="模拟 商户链接",kind="批发",counts=[0,12,0,0,0,0],src={"m":who}));print(who)')"
# 另一个商户没选主款，只选了驼色开衫：试衣间不能再摆主款的模特图。
export ORDOS_TEST_MERCHANT_SIDE="$(python3 -B -c 'from services.store import enroll;print(enroll("回归副款商户",["C03"])["code"])')"
node tests/shop.mjs
# 商品上架：组织者台贴分享文字上架，试衣间出两个店铺码，扫码页复制口令，下架后不再摆。
node tests/listing.mjs
# DIY 定制的服务端：对话和出图都用假数据，不联网、不花额度。
"$py" -B -m tests.diy
# AI 魔镜的服务端：看照片、挑衣服、出图都用假数据，照片也是假的。
"$py" -B -m tests.magic
# 试衣镜「让镜子帮我挑」：假摄像头放一张 AI 生成的人像，Xmax 换成假的。要有在售商品才有得挑，从正式数据只读拷一份。
ffmpeg -v error -y -loop 1 -i evals/人物/女1.jpg -t 2 -r 10 -vf "scale=720:960,format=yuv420p" "$ORDOS_DATA/cam.y4m"
env -u ORDOS_DATA "$py" -B -m evals.serve "$ORDOS_DATA/eval" --free --shot "evals/出图/17-男3-褐色T恤领+米色围巾.jpg" --port 18777 & mirror=$!
curl --retry 6 --retry-delay 1 --retry-connrefused -sf http://127.0.0.1:18777/ >/dev/null
node tests/pick.mjs "$ORDOS_DATA/cam.y4m" 18777
# 上身图验真：同一个评测试衣间，出图是存好的一张画偏了颜色的。
node tests/proof.mjs "$ORDOS_DATA/eval" 18777; kill "$mirror"
# 组织者台询单每页 12 条，排在造询单多的工艺草稿前面，要看的两条才在第一页。
node tests/desk.mjs
# 工艺草稿：看图填表是假的，配纱、尺寸、用纱工时、排针真跑；页面用它留下的那条询单。小工艺排针单是纯计算。
"$py" -B -m tests.craft
node tests/craft_page.mjs
python3 -B -m tests.knit
node tests/studio.mjs
node tests/content.mjs
node demo/xmax/material.mjs f471e9c03726 demo/xmax/input.mp4
../erpnext-lab/lab.sh run "$PWD/tests/review_probe.py" c01-ordos-7b29.lab.localhost
python3 -B -m tests.feedback
python3 -B -m tests.library
"$py" -B -m tests.gate
"$py" -B -m tests.atypica
"$py" -B -m tests.operations
"$py" -B -m tests.review_links
"$py" -B -m tests.expert_view
node tests/operations.mjs
# 故事片：模型接口全是假的，不联网、不花额度，合成真跑 ffmpeg。
"$py" -B -m tests.film
"$py" -B -m tests.film_research
"$py" -B -m tests.footage
