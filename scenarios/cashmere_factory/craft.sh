#!/bin/bash
# 工艺管理安装：应用拷进容器、重载版次单和「工艺管理」工作区、接上本机制版服务（services/cad.py），
# 再给首版 C01-V1 按版次尺寸打版入档（改款的 V2 留给版师在版次单上出图、确认）。
# 可重复执行。最后会重载 ERP 网页进程（影响同一实验室的其他站点几秒钟）。
set -euo pipefail
cd "$(dirname "$0")/../.."
site=c01-ordos-7b29.lab.localhost
erp=erpnext-lab-erp-1
bench=/home/frappe/frappe-bench
py=demo/garment-cad-mcp/.venv/bin/python
port=${ORDOS_CAD_PORT:-18767}
docker exec "$erp" bench --site "$site" backup >/dev/null
token=$("$py" -B -c 'from services.cad import token; print(token())')
docker cp apps/cashmere_hub "$erp:$bench/apps/"
# 旧「羊绒工艺台」页面的代码已从应用里删掉；docker cp 不删多余文件，容器里那份要单独清掉。
# 拷进去的文件属主是宿主机用户，容器里的 frappe 用户删不掉，用 root 删这一个目录。
docker exec -u 0 -w /tmp "$erp" python3 -c "import shutil; shutil.rmtree('$bench/apps/cashmere_hub/cashmere_hub/cashmere_hub/page/cashmere_studio', ignore_errors=True)"
# 口令从标准输入进容器，不上命令行。
printf '%s' "$token" | docker exec -i -w "$bench/sites" "$erp" "$bench/env/bin/python" -c "
import sys, frappe
from frappe.installer import update_site_config
frappe.init('$site')
update_site_config('ordos_cad_url', 'http://host.docker.internal:$port/cad')
update_site_config('ordos_cad_token', sys.stdin.read().strip())
"
../erpnext-lab/lab.sh run "$PWD/scenarios/cashmere_factory/studio.py" "$site"
docker exec "$erp" bench --site "$site" clear-cache
if ! lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
  mkdir -p var/logs
  nohup "$py" -B -m services.cad >>var/logs/cad.log 2>&1 &
  echo $! > var/logs/cad.pid
  for _ in 1 2 3 4 5 6 7 8 9 10; do lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 && break; sleep 1; done
fi
first=$(mktemp)
chmod 644 "$first"
cat > "$first" <<'PY'
from cashmere_hub import craft
doc = frappe.get_doc("Cashmere Revision", "C01-V1")
if not doc.cad_hash and doc.docstatus == 0:
    print(craft.cad_preview("C01-V1"))
print("C01-V1", frappe.db.get_value("Cashmere Revision", "C01-V1", ["cad_revision", "cad_hash"]))
PY
../erpnext-lab/lab.sh run "$first" "$site"
rm -f "$first"
../erpnext-lab/lab.sh web
echo "工艺管理已装好：http://$site:8190/desk/工艺管理 （干活在各版次单上：/desk/cashmere-revision）"
