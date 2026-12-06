@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

where docker >nul 2>nul
if %errorlevel% neq 0 (
    echo [X] 未检测到 Docker，请先安装 Docker Desktop
    pause
    exit /b 1
)

rem 配置一律走环境变量；仓库不提交任何 .env
if "%DB_PASSWORD%"=="" (
    set "DB_PASSWORD=changeme"
    echo [i] 未设置 DB_PASSWORD，本次使用 changeme（仅本地演示）
)
if "%INTERNAL_TOKEN%"=="" set "INTERNAL_TOKEN=dev-internal-token"

echo [..] 构建并启动容器（首次较慢，Maven 要下依赖）
docker compose up -d --build
if %errorlevel% neq 0 (
    echo [X] compose 启动失败，请看: docker compose logs
    pause
    exit /b 1
)

echo [..] 等待数据库启动...
set /a waitcount=0
:wait_db
docker compose exec -T db pg_isready -U lailcs >nul 2>nul
if %errorlevel% neq 0 (
    set /a waitcount+=1
    if !waitcount! geq 60 (
        echo [X] 数据库 60 秒内未就绪，请查看: docker compose logs db
        pause
        exit /b 1
    )
    timeout /t 1 /nobreak >nul
    goto wait_db
)
echo [OK] 数据库就绪

echo [..] 建表 + 存储过程
docker compose exec -T db psql -U lailcs -d lailcs -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" >nul
type db\01-tables.sql | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U lailcs -d lailcs -f -
type db\02-procedures.sql | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U lailcs -d lailcs -f -

echo [..] 等后端健康检查
set /a hwait=0
:wait_api
curl -fsS http://localhost:8000/api/v1/health >nul 2>nul
if %errorlevel% neq 0 (
    set /a hwait+=1
    if !hwait! geq 60 (
        echo [X] 后端 120 秒内未就绪，请查看: docker compose logs backend
        pause
        exit /b 1
    )
    timeout /t 2 /nobreak >nul
    goto wait_api
)
echo [OK] 后端就绪

echo.
echo [OK] 启动成功！种子账号：admin/admin123、surveyor1/123456、reviewer1/123456
echo    前端:    http://localhost:3000
echo    后端API: http://localhost:8000/api/v1
echo    推理:    http://localhost:8001/infer/health
pause
