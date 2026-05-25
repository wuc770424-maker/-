with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 去掉撑满的样式，改为内容自适应
old_main = ".main-content{flex:1;padding:0 14px 10px;position:relative;overflow-x:hidden;min-width:0;display:flex;flex-direction:column;}"
new_main = ".main-content{flex:1;padding:0 14px 10px;position:relative;overflow-x:hidden;min-width:0;}"
content = content.replace(old_main, new_main)

old_grid = ".main-grid{display:grid;grid-template-columns:1fr 1.4fr 1fr;gap:8px;position:relative;z-index:2;flex:1;min-height:0;}"
new_grid = ".main-grid{display:grid;grid-template-columns:1fr 1.4fr 1fr;gap:8px;position:relative;z-index:2;max-height:65vh;}"
content = content.replace(old_grid, new_grid)

old_col = ".col-flex{display:flex;flex-direction:column;gap:8px;min-height:0;}"
new_col = ".col-flex{display:flex;flex-direction:column;gap:8px;}"
content = content.replace(old_col, new_col)

old_pb = ".tech-panel .pb{padding:6px 8px;flex:1;overflow-y:auto;min-height:0;}"
new_pb = ".tech-panel .pb{padding:6px 8px;overflow-y:auto;max-height:280px;}"
content = content.replace(old_pb, new_pb)

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("布局已调整，留出约1/3底部空间!")
