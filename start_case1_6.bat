@echo off
chcp 65001 >nul
title CASE1.6 江汉区交通大队案件管理系统

cd /d D:\CASE1.6

echo ============================================
echo   江汉区交通大队案件管理系统
echo   正在启动...
echo ============================================
echo.
echo 登录地址: http://127.0.0.1:5000
echo 管理员账号: admin / 123456
echo.

REM 使用指定 Python 环境和启动脚本
"C:\Users\Administrator\Documents\Codex\python311\python.exe" "C:\Users\Administrator\Documents\Codex\run_case16.py"

if errorlevel 1 (
    echo.
    echo 启动失败，请检查以下文件是否存在：
    echo   Python: C:\Users\Administrator\Documents\Codex\python311\python.exe
    echo   启动器: C:\Users\Administrator\Documents\Codex\run_case16.py
    echo   数据库: C:\Users\Administrator\Documents\Codex\cases.db
    pause
)
pause