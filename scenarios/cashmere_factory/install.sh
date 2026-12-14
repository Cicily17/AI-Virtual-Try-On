#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
site=c01-ordos-7b29.lab.localhost
erp=erpnext-lab-erp-1
bench=/home/frappe/frappe-bench
# 依赖共享容器已有的三个实验室代码包，避免覆盖其他站点的代码。
docker exec "$erp" env/bin/python -c 'import ai_guard,ai_tasks,smart_sched'
docker exec "$erp" bench --site "$site" backup
installed=$(docker exec "$erp" bench --site "$site" list-apps)
for app in ai_guard ai_tasks smart_sched cashmere_hub; do
  if [[ "$app" == cashmere_hub ]]; then
    docker cp apps/cashmere_hub "$erp:$bench/apps/"
    docker exec "$erp" env/bin/python -c 'import site,pathlib; (pathlib.Path(site.getsitepackages()[0])/"cashmere_hub.pth").write_text("/home/frappe/frappe-bench/apps/cashmere_hub\n")'
    docker exec "$erp" sh -c 'grep -qx cashmere_hub sites/apps.txt || echo cashmere_hub >> sites/apps.txt'
  fi
  if ! grep -q "^$app " <<< "$installed"; then
    docker exec "$erp" bench --site "$site" install-app "$app"
  fi
done
docker exec "$erp" bench --site "$site" clear-cache
../erpnext-lab/lab.sh run "$PWD/scenarios/cashmere_factory/reviews.py" "$site"
../erpnext-lab/lab.sh run "$PWD/scenarios/cashmere_factory/studio.py" "$site"
