#!/bin/bash
# 一键启动(Linux/macOS)
set -e

if ! command -v docker &> /dev/null; then
    echo "[X] 未检测到 Docker,请先安装 Docker Desktop"
    exit 1
fi

if [ ! -f backend/.env ]; then
    cp backend/.env.example backend/.env
    echo "[i] 已生成 backend/.env,请按需修改密码与密钥"
fi
# 根目录 .env 供 docker compose 插值(${DB_PASSWORD}),两处密码必须一致
if [ ! -f .env ]; then
    cp .env.example .env
    echo "[i] 已生成根目录 .env(compose 插值用),请与 backend/.env 保持一致"
fi

docker compose up -d --build

echo "[..] 等待数据库启动..."
for i in {1..30}; do
    if docker compose exec -T db pg_isready -U lailcs &>/dev/null; then
        echo "[OK] 数据库就绪"
        break
    fi
    sleep 1
done

# 数据库迁移 + 存储过程(表建好后才能建过程)
docker compose exec backend alembic upgrade head
docker compose exec -T db psql -U lailcs -d lailcs -f /docker-entrypoint-initdb.d/02-procedures.sql

echo ""
echo "[OK] 启动成功!"
echo "   前端:   http://localhost:3000"
echo "   后端API: http://localhost:8000/docs"
echo "   推理:   http://localhost:8001"
