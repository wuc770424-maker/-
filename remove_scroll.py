with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 1. 去掉全局 tech-panel .pb 的 max-height 和 overflow 限制
old_pb = ".tech-panel .pb{padding:6px 8px;overflow-y:auto;max-height:280px;}"
new_pb = ".tech-panel .pb{padding:6px 8px;}"
content = content.replace(old_pb, new_pb)

# 2. 去掉 main-grid 的 max-height 限制
old_grid = ".main-grid{display:grid;grid-template-columns:1fr 1.4fr 1fr;gap:8px;position:relative;z-index:2;max-height:65vh;}"
new_grid = ".main-grid{display:grid;grid-template-columns:1fr 1.4fr 1fr;gap:8px;position:relative;z-index:2;}"
content = content.replace(old_grid, new_grid)

# 3. 保留原来单位明细表格的滚动（那个确实需要）
# 那个是内联样式，不受全局影响

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("已移除滚动限制!")
