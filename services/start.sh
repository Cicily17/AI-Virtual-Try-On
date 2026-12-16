#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
py=demo/garment-cad-mcp/.venv/bin/python
# 演示单据的日期跟着当天走（测试用的隔离数据目录不动 ERP）。
[ -n "${ORDOS_DATA:-}" ] || python3 -B scenarios/cashmere_factory/run.py --roll >/dev/null 2>&1 || echo "演示日期未拨到当天：ERP 没起来？" >&2
"$py" -B -m services.server &
front=$!
"$py" -B -m services.desk &
back=$!
# 制版服务：ERP 工艺台出图用。回归用的临时那套（设了 ORDOS_DATA）不起；端口已有人听（正式那套另起过）也不重复起。
# 它不进下面的存活检查，挂了只影响工艺台出图。
cad=
if [ -z "${ORDOS_DATA:-}" ] && ! lsof -nP -iTCP:"${ORDOS_CAD_PORT:-18767}" -sTCP:LISTEN >/dev/null 2>&1; then
  "$py" -B -m services.cad >>var/logs/cad.log 2>&1 &
  cad=$!
fi
trap 'kill "$front" "$back" $cad 2>/dev/null || true' EXIT
trap 'exit' INT TERM
while kill -0 "$front" && kill -0 "$back"; do sleep 3; done
exit 1
