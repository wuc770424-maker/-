"""
auto_backup.py - 自动备份脚本
功能：备份数据库 + uploads，自动清理旧备份
用法：
  python tools/auto_backup.py              # 手动运行
  python tools/auto_backup.py --keep 10    # 保留最近10份

配合 Windows 任务计划程序可定时自动运行
"""
import os
import sys
import shutil
import zipfile
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP_DIR = os.path.join(BASE_DIR, 'backups')
KEEP_COUNT = 7  # 默认保留最近7份

def do_backup():
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_name = f'backup_{ts}'
    backup_file = os.path.join(BACKUP_DIR, f'{backup_name}.zip')
    
    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    files_to_backup = []
    
    # 1. 数据库
    db_path = os.path.join(BASE_DIR, 'cases.db')
    if os.path.exists(db_path):
        files_to_backup.append(db_path)
    
    # 2. uploads 文件夹
    uploads_path = os.path.join(BASE_DIR, 'uploads')
    if os.path.exists(uploads_path):
        for root, dirs, files in os.walk(uploads_path):
            for f in files:
                fp = os.path.join(root, f)
                arcname = os.path.relpath(fp, BASE_DIR)
                files_to_backup.append((fp, arcname))
    
    # 打包
    with zipfile.ZipFile(backup_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for item in files_to_backup:
            if isinstance(item, tuple):
                zf.write(item[0], item[1])
            else:
                zf.write(item, os.path.basename(item))
    
    size_mb = os.path.getsize(backup_file) / 1024 / 1024
    print(f'[OK] 备份完成: {backup_name}.zip ({size_mb:.1f} MB)')
    
    # 清理旧备份
    clean_old_backups()
    return backup_file

def clean_old_backups():
    """保留最近 KEEP_COUNT 份，删除更早的"""
    if not os.path.exists(BACKUP_DIR):
        return
    backups = sorted([
        f for f in os.listdir(BACKUP_DIR)
        if f.startswith('backup_') and f.endswith('.zip')
    ], reverse=True)
    for old in backups[KEEP_COUNT:]:
        os.remove(os.path.join(BACKUP_DIR, old))
        print(f'  [清理] 已删除旧备份: {old}')

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='案件管理系统自动备份')
    parser.add_argument('--keep', type=int, default=KEEP_COUNT, help='保留最近备份份数')
    args = parser.parse_args()
    KEEP_COUNT = args.keep
    do_backup()
