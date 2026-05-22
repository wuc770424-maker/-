@echo off
chcp 65001 >nul
echo ========================================
echo   案件管理系统 - 定时备份安装脚本
echo ========================================
echo.

set "SCRIPT_DIR=%~dp0"
set "PROJECT_DIR=%SCRIPT_DIR%.."
set "PYTHON_EXE=python"
set "BACKUP_SCRIPT=%PROJECT_DIR%\tools\auto_backup.py"

REM 创建计划任务（每天凌晨2点备份）
schtasks /create /tn "CaseSystemDailyBackup" /tr "%PYTHON_EXE% %BACKUP_SCRIPT% --keep 7" /sc daily /st 02:00 /f

if %ERRORLEVEL% equ 0 (
    echo [OK] 定时备份任务已创建！
    echo   运行时间：每天 02:00
    echo   保留份数：最近7份
) else (
    echo [错误] 创建任务失败，请以管理员身份运行
)
echo.
pause
