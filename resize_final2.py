with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 对剩余的0.78rem做最后放大
content = content.replace("font-size:0.78rem", "font-size:0.92rem")

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("剩下的0.78rem已放大到0.92rem!")
