with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 添加布局填充样式
add_css = """
/* 填充页面底部空白 */
.main-content{flex:1;padding:0 14px 10px;position:relative;overflow-x:hidden;min-width:0;display:flex;flex-direction:column;}
.kpi-grid{margin-bottom:6px;}
.hb-grid{margin-bottom:6px;}
.main-grid{display:grid;grid-template-columns:1fr 1.4fr 1fr;gap:8px;position:relative;z-index:2;flex:1;min-height:0;}
.col-flex{display:flex;flex-direction:column;gap:8px;min-height:0;}
.tech-panel .pb{padding:6px 8px;flex:1;overflow-y:auto;min-height:0;}
.tech-panel{background:rgba(0,18,45,0.85);border:1px solid rgba(0,180,255,0.22);border-radius:5px;position:relative;z-index:2;backdrop-filter:blur(4px);display:flex;flex-direction:column;min-height:0;}
"""

# 替换原有的 .main-content 样式
old_main = ".main-content{flex:1;padding:0 14px 20px;position:relative;overflow-x:hidden;min-width:0;}"
new_main = ""

# Actually, let me just append the new CSS at the end of the <style> block
insert_pos = content.find("</style>")
if insert_pos >= 0:
    content = content[:insert_pos] + add_css + content[insert_pos:]
    
    with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
        f.write(content)
    print("添加布局填充样式完成!")
else:
    print("未找到</style>标签")
