#!/bin/bash
# 一键启动（Linux / macOS）
# 依赖：Docker Desktop / docker compose；首次构建约 10~15 分钟（Maven 下载依赖）
set -e

if ! command -v docker &> /dev/null; then
    echo "[X] 未检测到 Docker，请先安装 Docker Desktop"
    exit 1
fi

# 配置一律走环境变量；仓库不提交任何 .env（本机安全策略也禁止生成）
: "${DB_PASSWORD:?请先 export DB_PASSWORD（例如 export DB_PASSWORD=changeme）}"
export INTERNAL_TOKEN="${INTERNAL_TOKEN:-dev-internal-token}"

echo "[..] 构建并启动容器（首次较慢）"
docker compose up -d --build

echo "[..] 等待数据库启动"
for i in $(seq 1 60); do
    if docker compose exec -T db pg_isready -U "${POSTGRES_USER:-lailcs}" &>/dev/null; then
        echo "[OK] 数据库就绪"
        break
    fi
    sleep 1
done

echo "[..] 建表 + 存储过程（幂等：先清空 public 再按 DDL 建）"
docker compose exec -T db psql -U "${POSTGRES_USER:-lailcs}" -d "${POSTGRES_DB:-lailcs}" \
    -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" > /dev/null
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-lailcs}" -d "${POSTGRES_DB:-lailcs}" -f - < db/01-tables.sql
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-lailcs}" -d "${POSTGRES_DB:-lailcs}" -f - < db/02-procedures.sql

echo "[..] 等后端健康检查"
for i in $(seq 1 60); do
    if curl -fsS http://localhost:8000/api/v1/health &>/dev/null; then
        echo "[OK] 后端就绪"
        break
    fi
    sleep 2
done

echo ""
echo "[OK] 启动成功！种子账号：admin/admin123、surveyor1/123456、reviewer1/123456"
echo "   前端:    http://localhost:3000"
echo "   后端API: http://localhost:8000/api/v1"
echo "   推理:    http://localhost:8001/infer/health"
