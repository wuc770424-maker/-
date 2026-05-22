@echo off
chcp 65001 >nul
title 安装 案件管理系统 - 环境配置
cd /d %~dp0
echo ============================================
echo   案件管理系统 - 自动安装脚本
echo ============================================
echo.

echo [1/3] 检查 Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo [失败] Python 未安装
    echo 请先下载安装 Python 3.11+ (64位)
    echo 下载地址: https://www.python.org/downloads/
    echo 安装时务必勾选 "Add Python to PATH"
    pause
    exit /b 1
) else (
    for /f "tokens=2" %%v in ('python --version') do echo [成功] Python %%v
)

echo.
echo [2/3] 安装 Python 依赖包（离线模式）...
pip install --no-index --find-links=. -r requirements.txt
if errorlevel 1 (
    echo [失败] 依赖包安装失败
    pause
    exit /b 1
) else (
    echo [成功] 依赖包安装完成
)

echo.
echo [3/3] 创建桌面快捷方式...
powershell -Command "
\ = New-Object -ComObject WScript.Shell;
\ = \.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\\案件管理系统.lnk');
\.TargetPath = '%~dp0..\\start_case1_6.bat';
\.WorkingDirectory = '%~dp0..';
\.Description = '江汉区交通大队案件管理系统';
\.Save()
"
echo [成功] 桌面快捷方式已创建

echo.
echo ============================================
echo   安装完成!
echo ============================================
echo.
echo 启动方式:
echo   1. 双击桌面快捷方式
echo   2. 或双击 start_case1_6.bat
echo.
echo 登录地址: http://127.0.0.1:5000
echo.
pause
