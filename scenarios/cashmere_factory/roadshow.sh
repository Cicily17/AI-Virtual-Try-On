#!/bin/bash
# 路演和排练用：演示前存档，演示后一条命令还原。
# 工艺审核通过和封样不在这里：那两步必须由专家、版师本人在 ERP 网页上做。
set -euo pipefail
cd "$(dirname "$0")/../.."
site=c01-ordos-7b29.lab.localhost
lab=../erpnext-lab/lab.sh
name=ordos-pre-demo
store="${ORDOS_DATA:-var/store}"
case "${1:-}" in
  save)
    # ERP 整库快照，加一份本机询单库。存档前先把演示日期拨到当天。
    python3 -B scenarios/cashmere_factory/run.py --roll
    "$lab" snapshot save "$name" "$site"
    [ -f "$store/shop.db" ] && cp "$store/shop.db" "$store/pre-demo.db"
    echo "已存档。演示完运行 $0 restore"
    ;;
  restore)
    # 回到存档时的状态：封样、销售订单、工单、审核结论都退回去。会重启 ERP 网页进程。
    "$lab" snapshot restore "$name" "$site"
    [ -f "$store/pre-demo.db" ] && cp "$store/pre-demo.db" "$store/shop.db"
    python3 -B scenarios/cashmere_factory/run.py --roll
    echo "已还原到存档"
    ;;
  status)
    "$lab" run "$PWD/scenarios/cashmere_factory/status.py" "$site"
    ;;
  *)
    echo "用法：$0 save|restore|status" >&2
    exit 2
    ;;
esac
