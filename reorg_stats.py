with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 1. 从中间列移除"现场处理结案统计"面板
# 找到从 "现场处理结案统计" 到下一个 "</div>\n    </div>\n\n    <!-- 右列" 的内容
old_panel_start = """      <div class="tech-panel" style="flex:1">
        <div class="cr"></div><div class="cl"></div>
        <div class="pt">现场处理结案统计</div>"""

old_panel_end = "</div>\n      </div>\n    </div>\n\n    <!-- \u53f3\u5217"""

# 找到起止位置
start_idx = content.find(old_panel_start)
end_idx = content.find(old_panel_end, start_idx)

if start_idx >= 0 and end_idx >= 0:
    # 替换为空的占位flex
    replacement = """      <div class="tech-panel" style="flex:1">
        <div class="cr"></div><div class="cl"></div>
        <div class="pt">各单位接警排名</div>
        <div class="pb"><canvas id="unitChart" style="max-height:280px"></canvas></div>
      </div>
    </div>

    <!-- \u53f3\u5217"""
    content = content[:start_idx] + replacement + content[end_idx + len(old_panel_end):]
    print("已移除旧的现场处理结案统计面板")
else:
    print("未找到现场处理结案统计面板")
    if start_idx >= 0:
        print(f"start found at {start_idx}")
    if end_idx >= 0:
        print(f"end found at {end_idx}")

# 2. 在main-grid后面添加新的底部结案统计区域
main_grid_end = content.find("</div>\n</div>\n\n<script>")
if main_grid_end >= 0:
    new_section = """
  <!-- /main-grid -->

  <!-- ===== 底部：现场处理结案统计 ===== -->
  <div class="bottom-closed-section">
    <div class="tech-panel" style="flex:1;margin-top:8px;">
      <div class="cr"></div><div class="cl"></div>
      <div class="pt" style="font-size:1.1rem;">现场处理结案统计</div>
      <div class="pb">
        <!-- 顶部三个大数字 -->
        <div style="display:flex;gap:20px;margin-bottom:12px;">
          <div style="text-align:center;flex:1;background:rgba(0,40,20,0.4);border:1px solid rgba(0,255,136,0.2);border-radius:8px;padding:12px 0;">
            <div style="font-size:0.9rem;color:#4a9abe;margin-bottom:4px;">累计结案</div>
            <div style="font-size:3.2rem;font-weight:700;background:linear-gradient(180deg,#fff,#00ff88);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.closed_cnt }}
            </div>
            <div style="font-size:0.85rem;color:#3a5a7a;">{{ stats.closed_rate }}% 结案率</div>
          </div>
          <div style="text-align:center;flex:1;background:rgba(0,40,60,0.4);border:1px solid rgba(0,212,255,0.2);border-radius:8px;padding:12px 0;">
            <div style="font-size:0.9rem;color:#4a9abe;margin-bottom:4px;">本月结案</div>
            <div style="font-size:3.2rem;font-weight:700;background:linear-gradient(180deg,#fff,#00d4ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.month_closed_cnt }}
            </div>
            <div style="font-size:0.85rem;color:#3a5a7a;">条</div>
          </div>
          <div style="text-align:center;flex:1;background:rgba(40,0,60,0.4);border:1px solid rgba(180,79,255,0.2);border-radius:8px;padding:12px 0;">
            <div style="font-size:0.9rem;color:#4a9abe;margin-bottom:4px;">接警总量</div>
            <div style="font-size:3.2rem;font-weight:700;background:linear-gradient(180deg,#fff,#b44fff);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.total }}
            </div>
            <div style="font-size:0.85rem;color:#3a5a7a;">条</div>
          </div>
        </div>
        <!-- 各单位结案排名 -->
        {% if stats.closed_by_unit %}
        <div style="font-size:0.9rem;color:#4a9abe;margin-bottom:6px;">各单位现场处理结案</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          {% for u in stats.closed_by_unit %}
          <div class="loc-item" style="padding:4px 8px;background:rgba(0,25,50,0.5);border-radius:4px;">
            <div class="loc-name" style="font-size:0.85rem;">
              <span>{{ u.unit }}</span>
              <span style="color:#00ff88;font-size:1.2rem;font-weight:700;">{{ u.cnt }}</span>
            </div>
            <div class="loc-bar" style="height:8px;"><div class="loc-fill" style="background:linear-gradient(90deg,#004400,#00ff88);height:8px;border-radius:4px;width:{{ (u.cnt / stats.closed_cnt * 100) | int if stats.closed_cnt > 0 else 0 }}%"></div></div>
          </div>
          {% endfor %}
        </div>
        {% endif %}
      </div>
    </div>
  </div>
"""
    
    # 插入在 </div><!-- /main-grid --> 之后，<script> 之前
    insert_pos = content.rfind("</div><!-- /main-grid -->")
    if insert_pos >= 0:
        content = content[:insert_pos + len("</div><!-- /main-grid -->")] + new_section + content[main_grid_end:]
    else:
        content = content[:main_grid_end] + new_section + content[main_grid_end:]
    print("已添加底部结案统计区域")

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("完成！")
