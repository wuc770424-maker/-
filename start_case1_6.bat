@echo off
cd /d %~dp0
echo 正在启动案件管理系统...
python app.py
if errorlevel 1 (
    echo 启动失败，请确认已安装 Python 3.11+
    pause
)
