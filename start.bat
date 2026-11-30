@echo off
chcp 65001 >nul

where docker >nul 2>nul
if %errorlevel% neq 0 (
    echo [X] 未检测到 Docker,请先安装 Docker Desktop
    pause
    exit /b 1
)

if not exist backend\.env (
    copy backend\.env.example backend\.env
    echo [i] 已生成 backend\.env,请按需修改密码与密钥
)
if not exist .env (
    copy .env.example .env
    echo [i] 已生成根目录 .env(compose 插值用),请与 backend\.env 保持一致
)

docker compose up -d --build

echo [..] 等待数据库启动...
set /a waitcount=0
:wait_db
docker compose exec -T db pg_isready -U lailcs >nul 2>nul
if %errorlevel% neq 0 (
    set /a waitcount+=1
    if %waitcount% geq 30 (
        echo [X] 数据库 30 秒内未就绪,请查看: docker compose logs db
        pause
        exit /b 1
    )
    timeout /t 1 /nobreak >nul
    goto wait_db
)
echo [OK] 数据库就绪

docker compose exec backend alembic upgrade head
docker compose exec -T db psql -U lailcs -d lailcs -f /docker-entrypoint-initdb.d/02-procedures.sql

echo.
echo [OK] 启动成功!
echo    前端:   http://localhost:3000
echo    后端API: http://localhost:8000/docs
echo    推理:   http://localhost:8001
pause
