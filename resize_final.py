import re

with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

def enlarge_font(match):
    full = match.group(0)
    value_str = match.group(1)
    unit = match.group(2)
    
    val = float(value_str)
    if unit == "rem":
        if val < 2.0:
            if val <= 0.55:
                val = 0.72
            elif val <= 0.6:
                val = 0.78
            elif val <= 0.62:
                val = 0.82
            elif val <= 0.63:
                val = 0.85
            elif val <= 0.65:
                val = 0.85
            elif val <= 0.67:
                val = 0.88
            elif val <= 0.68:
                val = 0.88
            elif val <= 0.7:
                val = 0.9
            elif val <= 0.72:
                val = 0.9
            elif val <= 0.82:
                val = 0.95
            elif val <= 0.85:
                val = 1.0
            else:
                val = round(val * 1.2, 1)
            # Format without unnecessary trailing zeros
            if val == int(val):
                new_val = str(int(val))
            else:
                new_val = f"{val:.2g}"
            return f"font-size:{new_val}rem"
    elif unit == "px":
        val = int(val)
        if val <= 13:
            val = 14
        return f"font-size:{val}px"
    return full

# Fix regex to handle .68rem (no leading digit)
content = re.sub(r"font-size:(\d*\.?\d+)(rem|px)", enlarge_font, content)

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

# Check remaining
remaining = re.findall(r"font-size:\s*0\.[4-7]\d*rem", content)
if remaining:
    for r in remaining:
        print(f"  未放大: {r}")
else:
    print("所有字体已放大!")

print("完成!")
