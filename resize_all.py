with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 把所有 font-size 批量放大
import re

def enlarge_font(match):
    full = match.group(0)
    value = match.group(1)
    unit = match.group(2)
    
    if unit == "rem":
        val = float(value)
        if val < 2.0:  # 只放大小于2rem的
            if val <= 0.55:
                val = 0.72
            elif val <= 0.62:
                val = 0.78
            elif val <= 0.63:
                val = 0.82
            elif val <= 0.65:
                val = 0.85
            elif val <= 0.68:
                val = 0.85
            elif val <= 0.7:
                val = 0.88
            elif val <= 0.72:
                val = 0.88
            elif val <= 0.82:
                val = 0.92
            elif val <= 0.85:
                val = 1.0
            new_val = f"{val:.1g}" if val == int(val) else f"{val:.2g}"
            return f"font-size:{new_val}rem"
    elif unit == "px":
        val = int(value)
        if val <= 13:
            val = 14
        return f"font-size:{val}px"
    
    return full

content = re.sub(r"font-size:(\d+\.?\d*)(rem|px)", enlarge_font, content)

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

# 统计剩余小字体
remaining = re.findall(r"font-size:[\s]*0\.[5-7]\d*rem", content)
if remaining:
    print("仍有小字体未放大:")
    for r in remaining[:10]:
        print(f"  {r}")
else:
    print("所有字体已放大!")

print("完成!")
