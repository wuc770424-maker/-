@echo off
chcp 65001 >nul
title CASE1.6 江汉区交通大队案件管理系统

cd /d "%~dp0"

echo ============================================
echo   江汉区交通大队案件管理系统
echo   正在启动...
echo ============================================
echo.
echo 登录地址: http://127.0.0.1:5000
echo 管理员账号: admin / 123456
echo.

REM 使用系统 Python 启动应用
python app.py

if errorlevel 1 (
    echo.
    echo 启动失败，请检查以下条件：
    echo   1. Python 3.10+ 已安装
    echo   2. 依赖包已安装（运行 soft\install.bat）
    echo   3. app.py 和 cases.db 存在于当前目录
    pause
)
pause
