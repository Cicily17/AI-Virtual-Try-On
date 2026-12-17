#!/bin/bash
# 服务器上起制版服务：单独一个容器，只接进 ERP 的 docker 网络，不对外开端口；只挂它用得到的目录，看不到密钥和询单。
# demo/C01 是首版登记的图纸和商品图，var/store/diy 是定制设计图：封样要核对商品图在不在，不挂就封不了样。
# 镜像先按 cad.Dockerfile 编好（ordos-cad）。可重复执行：换新代码后再跑一遍就是重启。
set -euo pipefail
cd "$(dirname "$0")/../.."
net=${ORDOS_CAD_NET:-erpnext-lab_default}
mkdir -p var/cad var/store/diy
[ -s var/cad/token ] || (umask 077; openssl rand -hex 16 > var/cad/token)
docker rm -f ordos-cad >/dev/null 2>&1 || true
docker run -d --name ordos-cad --restart unless-stopped --network "$net" --memory 1200m --cpus 2 --ulimit core=0 \
  --user "$(stat -c %u:%g var/cad)" -e HOME=/tmp -e ORDOS_CAD_BIND=0.0.0.0 \
  -v "$PWD/services:/app/services:ro" -v "$PWD/web/fit:/app/web/fit:ro" -v "$PWD/var/cad:/app/var/cad" \
  -v "$PWD/demo/C01:/app/demo/C01:ro" -v "$PWD/var/store/diy:/app/var/store/diy:ro" \
  ordos-cad >/dev/null
for _ in $(seq 20); do
  docker exec ordos-cad /venv/bin/python -c 'import socket; socket.create_connection(("127.0.0.1", 18767), 1)' 2>/dev/null && { echo "制版服务已起：http://ordos-cad:18767/cad（只有 ERP 网络里能访问）"; exit 0; }
  sleep 1
done
docker logs --tail 30 ordos-cad
exit 1
