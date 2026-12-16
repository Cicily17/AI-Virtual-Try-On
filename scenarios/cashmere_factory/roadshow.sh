#!/bin/bash
# 路演和排练用：演示前存档，演示后一条命令还原。
# 工艺审核通过和封样不在这里：那两步必须由专家、版师本人在 ERP 网页上做。
set -euo pipefail
cd "$(dirname "$0")/../.."
site=c01-ordos-7b29.lab.localhost
lab=../erpnext-lab/lab.sh
name=ordos-pre-demo
store="${ORDOS_DATA:-var/store}"
cad="${ORDOS_CAD_HOME:-var/cad}"

# 制版工程（工艺台出的图和修改历史）跟 ERP 一起存、一起退，不然还原后两边对不上。
# 这里不删东西：旧存档和被换下来的工程都改名留在 snapshots 里，占地方了自己清。
# 制版服务每次请求都读磁盘，不用重启；别在有人正点工艺台时还原。同目录的口令文件不碰。
cad_save() {
  [ -d "$cad/projects" ] || return 0
  mkdir -p "$cad/snapshots"
  if [ -d "$cad/snapshots/$name" ]; then
    mv "$cad/snapshots/$name" "$cad/snapshots/$name.$(date +%m%d-%H%M%S)"
  fi
  cp -Rp "$cad/projects" "$cad/snapshots/$name"
}
cad_restore() {
  if [ ! -d "$cad/snapshots/$name" ]; then
    echo "制版工程没有存档，没退：排练时在工艺台出的图还在" >&2
    return 0
  fi
  local at
  at=$(date +%m%d-%H%M%S)
  # 先拷好再换，中间几乎没有空窗。
  cp -Rp "$cad/snapshots/$name" "$cad/projects.restoring.$at"
  if [ -d "$cad/projects" ]; then
    mv "$cad/projects" "$cad/snapshots/before-restore.$at"
  fi
  mv "$cad/projects.restoring.$at" "$cad/projects"
}

case "${1:-}" in
  save)
    # ERP 整库快照，加一份本机询单库和制版工程。存档前先把演示日期拨到当天。
    python3 -B scenarios/cashmere_factory/run.py --roll
    "$lab" snapshot save "$name" "$site"
    [ -f "$store/shop.db" ] && cp "$store/shop.db" "$store/pre-demo.db"
    cad_save
    echo "已存档。演示完运行 $0 restore"
    ;;
  restore)
    # 回到存档时的状态：封样、销售订单、工单、审核结论、制版工程都退回去。会重启 ERP 网页进程。
    "$lab" snapshot restore "$name" "$site"
    [ -f "$store/pre-demo.db" ] && cp "$store/pre-demo.db" "$store/shop.db"
    cad_restore
    # 存档可能早于后来加的表和列（商户、分配的工厂）：用新进程打开一次补齐，运行中的服务不用重启。
    ORDOS_DATA="$store" python3 -B -c 'from services import store
with store.db(): pass'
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
