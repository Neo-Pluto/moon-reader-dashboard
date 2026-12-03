#!/usr/bin/env bash
# 服务器端一键安装：/home/moonreader 下构建并启动，然后自检健康状态
set -euo pipefail

APP_DIR="${APP_DIR:-/home/moonreader}"
PORT="${MR_PORT:-8080}"
cd "$APP_DIR"

fail() { echo "✗ $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "未安装 docker"
docker compose version >/dev/null 2>&1 || fail "未安装 docker compose v2 插件"
docker info >/dev/null 2>&1 || fail "当前用户无权访问 Docker（试试 sudo，或 usermod -aG docker \$USER 后重新登录）"

mkdir -p data/covers data/backups data/tmp
[ -f .env ] || cp .env.example .env

echo "==> 1/3 构建镜像"
if ! docker compose build; then
  cat >&2 <<'EOF'
✗ 构建失败。若原因是拉取 python:3.12-slim 失败（服务器无法访问镜像仓库），
  请在一台能联网的机器上执行：
      docker pull python:3.12-slim
      docker save python:3.12-slim -o python312.tar
  把 python312.tar 拷到服务器后：
      docker load -i python312.tar
  然后重新运行本脚本。
EOF
  exit 1
fi

echo "==> 2/3 启动容器"
docker compose up -d

echo "==> 3/3 等待健康检查"
ok=0
for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
[ "$ok" = 1 ] || { docker compose logs --tail 40; fail "服务未在 40 秒内就绪"; }

echo
echo "✓ 已启动"
docker compose ps
echo
curl -s "http://127.0.0.1:${PORT}/api/health"; echo
echo
echo "面板地址: http://$(hostname -I 2>/dev/null | awk '{print $1}'):${PORT}/"
echo "数据目录: ${APP_DIR}/data"
