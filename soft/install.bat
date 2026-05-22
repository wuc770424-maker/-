@echo off
chcp 65001 >nul
title 安装 案件管理系统
cd /d %~dp0
echo ============================================
echo   江汉区交通大队案件管理系统 - 安装程序
echo ============================================
echo.

REM 检查Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [1/3] Python 未安装，尝试自动下载...
    echo.
    if not exist python-3.11.9-amd64.exe (
        echo 正在从官方源下载 Python 3.11.9...
        powershell -Command "try { \ = New-Object System.Net.WebClient; \.Headers['User-Agent'] = 'Mozilla/5.0'; \.DownloadFile('https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe', 'python-3.11.9-amd64.exe'); Write-Host '下载成功' } catch { Write-Host '下载失败，请手动下载安装' -ForegroundColor Red }"
    )
    if exist python-3.11.9-amd64.exe (
        echo 正在安装 Python...
        start /wait python-3.11.9-amd64.exe /quiet InstallAllUsers=1 PrependPath=1 Include_test=0
        echo Python 安装完成
    ) else (
        echo.
        echo !!! 无法自动下载 Python，请手动操作 !!!
        echo   1. 打开 https://www.python.org/downloads/
        echo   2. 下载 Python 3.11+ (64位)
        echo   3. 安装时勾选 "Add Python to PATH"
        pause
        exit /b 1
    )
) else (
    for /f "tokens=2" %%v in ('python --version') do echo [1/3] Python %%v - 已安装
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
powershell -Command "\ = New-Object -ComObject WScript.Shell; \ = \.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\\案件管理系统.lnk'); \.TargetPath = '%~dp0..\\start_case1_6.bat'; \.WorkingDirectory = '%~dp0..'; \.Description = '江汉区交通大队案件管理系统'; \.Save()"
echo [成功] 桌面快捷方式已创建

echo.
echo ============================================
echo   安装完成!
echo ============================================
echo.
echo 启动方式: 双击桌面 "案件管理系统" 快捷方式
echo 或运行: start_case1_6.bat
echo.
echo 登录地址: http://127.0.0.1:5000
echo 管理员账号: admin / 123456
echo.
pause
