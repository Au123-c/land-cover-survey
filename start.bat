@echo off
setlocal
pushd "%~dp0" || exit /b 1
docker compose version >nul 2>nul
if errorlevel 1 (
    echo Docker Compose v2 is required. See README.md.
    popd
    exit /b 1
)
docker compose up -d --build --wait
set "result=%ERRORLEVEL%"
if "%result%"=="0" echo Open http://127.0.0.1:3000/ in your browser.
popd
exit /b %result%
