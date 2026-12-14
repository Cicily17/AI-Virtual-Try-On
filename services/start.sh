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
trap 'kill "$front" "$back" 2>/dev/null || true' EXIT
trap 'exit' INT TERM
while kill -0 "$front" && kill -0 "$back"; do sleep 3; done
exit 1
