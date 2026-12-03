#!/usr/bin/env bash
# 在服务器上执行：构建并启动 Moon Reader Hub
set -euo pipefail

APP_DIR="${APP_DIR:-/home/moonreader}"
cd "$APP_DIR"

mkdir -p data/covers data/backups data/tmp

if [ ! -f .env ]; then
  sed -e 's/^MR_PASSWORD=.*/MR_PASSWORD=/' .env.example > .env 2>/dev/null || true
fi

echo "==> 构建镜像（首次需要能访问 Docker 镜像仓库）"
docker compose build

echo "==> 启动"
docker compose up -d

echo "==> 状态"
docker compose ps
echo
echo "面板地址: http://<服务器IP>:8080/"
