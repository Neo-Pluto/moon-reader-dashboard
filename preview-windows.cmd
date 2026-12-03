@echo off
rem 本机预览（Windows）：不依赖 Docker，直接跑在 http://127.0.0.1:8080
setlocal
cd /d "%~dp0"
if not defined MR_DATA_DIR set "MR_DATA_DIR=%~dp0data"
if not defined MR_PORT set "MR_PORT=8080"

set "PY=py"
where py >nul 2>nul || set "PY=python"

echo 启动 Moon Reader Hub（数据目录: %MR_DATA_DIR%）
start "" /b cmd /c "timeout /t 2 >nul & start http://127.0.0.1:%MR_PORT%/"
"%PY%" run.py
