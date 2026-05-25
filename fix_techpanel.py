with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# Add display:flex to tech-panel in the original CSS
old_tp = ".tech-panel{background:rgba(0,18,45,0.85);border:1px solid rgba(0,180,255,0.22);border-radius:5px;position:relative;z-index:2;backdrop-filter:blur(4px);}"
new_tp = ".tech-panel{background:rgba(0,18,45,0.85);border:1px solid rgba(0,180,255,0.22);border-radius:5px;position:relative;z-index:2;backdrop-filter:blur(4px);display:flex;flex-direction:column;min-height:0;}"

if old_tp in content:
    content = content.replace(old_tp, new_tp)
    with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
        f.write(content)
    print("tech-panel样式已更新!")
else:
    print("未找到原tech-panel样式")
    # Look for it
    idx = content.find("tech-panel{")
    if idx >= 0:
        print(content[idx:idx+200])
