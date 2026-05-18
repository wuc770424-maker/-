#!/usr/bin/env python3
"""
模块化重构脚本 - 将 app.py 中的路由拆分到蓝图中
"""
import re
import sys
import os

def find_route_blocks(lines):
    """找出 app.py 中所有 @app.route 及其对应函数定义的行范围"""
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # 找到 @app.route 注释
        if line.strip().startswith('@app.route('):
            start = i
            routes = []
            # 收集所有 @app.route 装饰器
            while i < len(lines) and lines[i].strip().startswith('@app.route('):
                routes.append(lines[i].strip())
                i += 1
            
            # 跳过空行
            while i < len(lines) and lines[i].strip() == '':
                i += 1
            
            # 此时应该有一个 def 定义
            if i < len(lines) and lines[i].strip().startswith('def '):
                func_def = i
                # 提取函数名
                func_match = re.match(r'def\s+(\w+)\s*\(', lines[i].strip())
                func_name = func_match.group(1) if func_match else 'unknown'
                
                # 找到下一个顶层元素（下一个缩进=0 的 def/@app.route/@app.context_processor/@app.before_request）
                # 或者文件结尾
                func_end = len(lines) - 1
                i = func_def + 1
                while i < len(lines):
                    stripped = lines[i].strip()
                    # Any top-level (indent=0) non-comment, non-empty line that is:
                    # - a def (new function)
                    # - starts with @ (new decorator)  
                    # - other code (imports, assignments, etc.)
                    # marks the end of the current function
                    cur_indent = len(lines[i]) - len(stripped)
                    if stripped and cur_indent == 0:
                        if stripped.startswith('#') or stripped.startswith('"""'):
                            i += 1
                            continue
                        if stripped.startswith('def ') and lines[i].endswith(':'):
                            func_end = i - 1
                            while func_end > start and lines[func_end].strip() == '':
                                func_end -= 1
                            break
                        elif stripped.startswith('@'):
                            # Check if this decorator applies to a top-level function
                            for j in range(i + 1, min(i + 5, len(lines))):
                                if lines[j].strip().startswith('def ') and lines[j].strip().endswith(':'):
                                    if len(lines[j]) - len(lines[j].lstrip()) == 0:
                                        func_end = i - 1
                                        while func_end > start and lines[func_end].strip() == '':
                                            func_end -= 1
                                        break
                            if func_end < len(lines) - 1:
                                break
                        else:
                            # Non-comment, non-def, non-decorator top-level code = function ended
                            # But skip function-level helpers / nested defs
                            # If the line is a simple expression at indent 0, it's the next item
                            func_end = i - 1
                            while func_end > start and lines[func_end].strip() == '':
                                func_end -= 1
                            break
                    i += 1
                
                blocks.append({
                    'name': func_name,
                    'routes': routes,
                    'start': start,
                    'end': func_end,
                    'lines': lines[start:func_end+1],
                    'func_def': func_def,
                })
                i = func_end + 1
            else:
                i = start + 1
        else:
            i += 1
    return blocks

def extract_url(r):
    """从 @app.route('/path') 行中提取 URL 路径"""
    m = re.search(r"@app\.route\(['\"]([^'\"]+)['\"]", r)
    if m:
        return m.group(1)
    return ''

def route_to_blueprint_category(routes, func_name):
    """将路由/函数名分类到蓝图"""
    for r in routes:
        url = extract_url(r)
        if not url:
            continue
        if url == '/' or url.startswith('/case/') or url == '/cases' or url == '/search':
            return 'case'
        if url.startswith('/modification') or url.startswith('/closed_case_review') or url == '/my_cases':
            return 'case'
        if url.startswith('/api/similar') or url.startswith('/api/cases_by_plate') or url.startswith('/api/check_duplicate'):
            return 'case'
        if url == '/api/cases.json':
            return 'case'
        if url.startswith('/case_review'):
            return 'case'
        if url.startswith('/uploads/'):
            return 'case'
    for r in routes:
        url = extract_url(r)
        if not url:
            continue
        if url.startswith('/incident') or url.startswith('/incidents') or url == '/my_dispatches':
            return 'incident'
        if url.startswith('/api/') and ('incident' in url or 'returned' in url or 'merge' in url or 'officer' in url):
            return 'incident'
        if url.startswith('/video/'):
            return 'video'
        if url.startswith('/users') or url.startswith('/user/'):
            return 'user'
        if url.startswith('/analysis') or url.startswith('/stats') or url.startswith('/group_stats') or url.startswith('/command_stats'):
            return 'stats'
        if url.startswith('/api/location_stats'):
            return 'stats'
        if url.startswith('/system_stats') or url.startswith('/system_settings'):
            return 'system'
        if url == '/api/health':
            return 'remove'
        if url == '/reconcile':
            return 'remove'
        if url == '/login' or url == '/logout':
            return 'keep'
    # Check function name for cases
    if func_name in ('serve_upload',):
        return 'case'
    return 'keep'  # default: keep in app

def convert_routes_to_bp(block):
    """将 app.route 装饰器转换为 bp.route"""
    result = []
    for line in block['lines']:
        stripped = line.strip()
        if stripped.startswith('@app.route('):
            result.append(line.replace('@app.route(', '@bp.route(', 1))
        elif stripped.startswith('@app.context_processor') or stripped.startswith('@app.before_request'):
            result.append(line.replace('@app.', '@bp.', 1))
        elif stripped.startswith('def '):
            result.append(line)
        else:
            result.append(line)
    return result

def build_blueprint_header(module_name, bp_name, extra_imports=None):
    """构建蓝图文件头部"""
    header = f"""# {module_name} - {bp_name}
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('{module_name}', __name__, template_folder='templates')

"""
    return header

def build_all_blueprints(blocks):
    """生成所有蓝图文件"""
    blueprints = {
        'case': [],
        'incident': [],
        'stats': [],
        'system': [],
        'user': [],
        'video': [],
    }
    
    # Helper functions for blueprints
    helpers = {
        'case': ['serve_upload', '_norm'],
        'incident': ['gen_incident_number', 'build_periods', 'date_filter', 'calc_duration'],
        'video': ['gen_incident_number'],
    }
    
    for block in blocks:
        cat = route_to_blueprint_category(block['routes'], block['name'])
        if cat in blueprints:
            blueprints[cat].append(block)
    
    return blueprints, helpers

def generate_blueprint_file(module_name, bp_name, blocks, extra_helpers=None):
    """生成蓝图文件内容"""
    header = build_blueprint_header(module_name, bp_name)
    
    # Add deduplicated helpers at the end
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_case_bp(blocks):
    """Generate case_bp.py with ALL case-related routes including case_review"""
    header = build_blueprint_header('case', '案件核心蓝图')
    
    # Add serve_upload helper before the routes
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_incident_bp(blocks):
    """Generate incident_bp.py"""
    header = build_blueprint_header('incident', '接警管理蓝图')
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_stats_bp(blocks):
    """Generate stats_bp.py"""
    header = build_blueprint_header('stats', '统计分析蓝图')
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_system_bp(blocks):
    """Generate system_bp.py"""
    header = build_blueprint_header('system', '系统设置蓝图')
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_user_bp(blocks):
    """Generate user_bp.py"""
    header = build_blueprint_header('user', '用户管理蓝图')
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def generate_video_bp(blocks):
    """Generate video_bp.py"""
    from flask import Blueprint, render_template, request, redirect, url_for, session, flash
    from db import get_db
    from auth import require_role
    import datetime
    
    header = """# video_bp.py - 视频快处蓝图
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from db import get_db
from auth import require_role, can_edit_case, is_case_group_officer
import datetime
import re
import json
import sqlite3
import os

bp = Blueprint('video', __name__, template_folder='templates')


def gen_incident_number(source='command'):
    \"\"\"生成接警单号：JJ-YYYY-NNNN 或 SP-YYYY-NNNN\"\"\"
    prefix = 'SP' if source == 'video' else 'JJ'
    year = datetime.datetime.now().year
    db = get_db()
    row = db.execute(
        \"SELECT COUNT(*) as cnt FROM incidents WHERE incident_number LIKE ?\",
        (f'{prefix}-{year}-%',)
    ).fetchone()
    db.close()
    seq = (row['cnt'] if row else 0) + 1
    return f'{prefix}-{year}-{seq:04d}'

"""
    content = header
    
    for block in blocks:
        route_lines = convert_routes_to_bp(block)
        content += '\n'.join(route_lines) + '\n\n'
    
    return content

def find_helper_functions(lines):
    """Find helper functions in app.py that are needed by blueprints"""
    helpers = {}
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith('def ') and stripped.endswith(':'):
            func_name = re.match(r'def\s+(\w+)\s*\(', stripped)
            if func_name:
                name = func_name.group(1)
                start = i
                indent = len(lines[i]) - len(lines[i].lstrip())
                i += 1
                # Skip docstring
                if i < len(lines) and lines[i].strip().startswith('"""'):
                    i += 1
                    while i < len(lines) and not lines[i].strip().endswith('"""'):
                        i += 1
                    i += 1
                # Find end
                while i < len(lines):
                    s = lines[i].strip()
                    if s:
                        cur_indent = len(lines[i]) - len(s)
                        if cur_indent <= indent:
                            break
                    i += 1
                helpers[name] = (start, i - 1)
                continue
        i += 1
    return helpers

def main():
    with open(r'E:\case1.2\app.py', 'r', encoding='utf-8') as f:
        content = f.read()
    lines = content.split('\n')
    
    # Find all route blocks
    blocks = find_route_blocks(lines)
    
    # Categorize
    case_blocks = []
    incident_blocks = []
    stats_blocks = []
    system_blocks = []
    user_blocks = []
    video_blocks = []
    keep_blocks = []
    remove_blocks = []
    
    for b in blocks:
        cat = route_to_blueprint_category(b['routes'], b['name'])
        if cat == 'case':
            case_blocks.append(b)
        elif cat == 'incident':
            incident_blocks.append(b)
        elif cat == 'stats':
            stats_blocks.append(b)
        elif cat == 'system':
            system_blocks.append(b)
        elif cat == 'user':
            user_blocks.append(b)
        elif cat == 'video':
            video_blocks.append(b)
        elif cat == 'keep':
            keep_blocks.append(b)
        elif cat == 'remove':
            remove_blocks.append(b)
    
    # Print summary
    print(f"Total route blocks: {len(blocks)}")
    print(f"  case: {len(case_blocks)}")
    print(f"  incident: {len(incident_blocks)}")
    print(f"  stats: {len(stats_blocks)}")
    print(f"  system: {len(system_blocks)}")
    print(f"  user: {len(user_blocks)}")
    print(f"  video: {len(video_blocks)}")
    print(f"  keep: {len(keep_blocks)}")
    print(f"  remove: {len(remove_blocks)}")
    
    # Debug: show all blocks with routes and line ranges
    for cat_name, cat_blocks in [('case', case_blocks), ('incident', incident_blocks),
                                   ('stats', stats_blocks), ('system', system_blocks),
                                   ('user', user_blocks), ('video', video_blocks),
                                   ('keep', keep_blocks), ('remove', remove_blocks)]:
        for b in cat_blocks:
            print(f"  [{cat_name}] {b['name']:30s} lines {b['start']:4d}-{b['end']:4d}  {b['routes']}")
    
    # Generate blueprint files
    print("\n=== Generating case_bp.py ===")
    case_content = generate_case_bp(case_blocks)
    with open(r'E:\case1.2\case_bp.py', 'w', encoding='utf-8') as f:
        f.write(case_content)
    print(f"Written {len(case_content)} chars")
    
    print("\n=== Generating incident_bp.py ===")
    incident_content = generate_incident_bp(incident_blocks)
    with open(r'E:\case1.2\incident_bp.py', 'w', encoding='utf-8') as f:
        f.write(incident_content)
    print(f"Written {len(incident_content)} chars")
    
    print("\n=== Generating stats_bp.py ===")
    stats_content = generate_stats_bp(stats_blocks)
    with open(r'E:\case1.2\stats_bp.py', 'w', encoding='utf-8') as f:
        f.write(stats_content)
    print(f"Written {len(stats_content)} chars")
    
    print("\n=== Generating system_bp.py ===")
    system_content = generate_system_bp(system_blocks)
    with open(r'E:\case1.2\system_bp.py', 'w', encoding='utf-8') as f:
        f.write(system_content)
    print(f"Written {len(system_content)} chars")
    
    print("\n=== Generating user_bp.py ===")
    user_content = generate_user_bp(user_blocks)
    with open(r'E:\case1.2\user_bp.py', 'w', encoding='utf-8') as f:
        f.write(user_content)
    print(f"Written {len(user_content)} chars")
    
    print("\n=== Generating video_bp.py ===")
    video_content = generate_video_bp(video_blocks)
    with open(r'E:\case1.2\video_bp.py', 'w', encoding='utf-8') as f:
        f.write(video_content)
    print(f"Written {len(video_content)} chars")
    
    # Generate new app.py
    print("\n=== Generating app.py (modularized) ===")
    
    # Build set of line ranges to remove
    removal_lines = set()
    for block in case_blocks + incident_blocks + stats_blocks + system_blocks + user_blocks + video_blocks + remove_blocks:
        for l in range(block['start'], block['end'] + 1):
            removal_lines.add(l)
    
    new_lines = []
    for i, line in enumerate(lines):
        if i not in removal_lines:
            new_lines.append(line)
    
    # Add blueprint imports and registration before if __name__
    bp_registration = '''
# ==================== 蓝图注册 ====================
from case_bp import bp as case_bp
from incident_bp import bp as incident_bp
from stats_bp import bp as stats_bp
from system_bp import bp as system_bp
from user_bp import bp as user_bp
from video_bp import bp as video_bp

app.register_blueprint(case_bp)
app.register_blueprint(incident_bp)
app.register_blueprint(stats_bp)
app.register_blueprint(system_bp)
app.register_blueprint(user_bp)
app.register_blueprint(video_bp)
'''
    
    # Find where to insert: before if __name__ == '__main__'
    insert_pos = None
    for i in range(len(new_lines) - 1, -1, -1):  # search from end
        stripped = new_lines[i].strip()
        if stripped.startswith("if __name__ == '"):
            insert_pos = i
            break
    
    if insert_pos is not None:
        new_lines.insert(insert_pos, bp_registration)
    else:
        new_lines.append(bp_registration)
    
    new_app_content = '\n'.join(new_lines)
    with open(r'E:\case1.2\app.py', 'w', encoding='utf-8') as f:
        f.write(new_app_content)
    
    print(f"app.py rewritten: {len(new_lines)} lines")

if __name__ == '__main__':
    main()
