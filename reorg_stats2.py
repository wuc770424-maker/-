with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 在main-grid结束之后，main-content结束之前插入底部区域
# 找到 </div><!-- /main-grid --> 之后
main_grid_marker = "</div><!-- /main-grid -->"
insert_pos = content.find(main_grid_marker)

if insert_pos >= 0:
    new_section = """
  <!-- ===== \u5e95\u90e8\uff1a\u73b0\u573a\u5904\u7406\u7ed3\u6848\u7edf\u8ba1 ===== -->
  <div class="bottom-closed-section">
    <div class="tech-panel" style="flex:1;margin-top:8px;">
      <div class="cr"></div><div class="cl"></div>
      <div class="pt" style="font-size:1.1rem;">\u73b0\u573a\u5904\u7406\u7ed3\u6848\u7edf\u8ba1</div>
      <div class="pb">
        <!-- \u9876\u90e8\u4e09\u4e2a\u5927\u6570\u5b57 -->
        <div style="display:flex;gap:20px;margin-bottom:12px;">
          <div style="text-align:center;flex:1;background:rgba(0,40,20,0.4);border:1px solid rgba(0,255,136,0.2);border-radius:8px;padding:15px 0;">
            <div style="font-size:1rem;color:#4a9abe;margin-bottom:4px;">\u7d2f\u8ba1\u7ed3\u6848</div>
            <div style="font-size:3.5rem;font-weight:700;background:linear-gradient(180deg,#fff,#00ff88);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.closed_cnt }}
            </div>
            <div style="font-size:0.9rem;color:#3a5a7a;">{{ stats.closed_rate }}% \u7ed3\u6848\u7387</div>
          </div>
          <div style="text-align:center;flex:1;background:rgba(0,40,60,0.4);border:1px solid rgba(0,212,255,0.2);border-radius:8px;padding:15px 0;">
            <div style="font-size:1rem;color:#4a9abe;margin-bottom:4px;">\u672c\u6708\u7ed3\u6848</div>
            <div style="font-size:3.5rem;font-weight:700;background:linear-gradient(180deg,#fff,#00d4ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.month_closed_cnt }}
            </div>
            <div style="font-size:0.9rem;color:#3a5a7a;">\u6761</div>
          </div>
          <div style="text-align:center;flex:1;background:rgba(40,0,60,0.4);border:1px solid rgba(180,79,255,0.2);border-radius:8px;padding:15px 0;">
            <div style="font-size:1rem;color:#4a9abe;margin-bottom:4px;">\u63a5\u8b66\u603b\u91cf</div>
            <div style="font-size:3.5rem;font-weight:700;background:linear-gradient(180deg,#fff,#b44fff);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1.2;">
              {{ stats.total }}
            </div>
            <div style="font-size:0.9rem;color:#3a5a7a;">\u6761</div>
          </div>
        </div>
        <!-- \u5404\u5355\u4f4d\u7ed3\u6848\u6392\u540d -->
        {% if stats.closed_by_unit %}
        <div style="font-size:0.9rem;color:#4a9abe;margin-bottom:6px;">\u5404\u5355\u4f4d\u73b0\u573a\u5904\u7406\u7ed3\u6848</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          {% for u in stats.closed_by_unit %}
          <div class="loc-item" style="padding:6px 10px;background:rgba(0,25,50,0.5);border-radius:4px;">
            <div class="loc-name" style="font-size:0.85rem;margin-bottom:4px;">
              <span>{{ u.unit }}</span>
              <span style="color:#00ff88;font-size:1.4rem;font-weight:700;">{{ u.cnt }}</span>
            </div>
            <div class="loc-bar" style="height:10px;"><div class="loc-fill" style="background:linear-gradient(90deg,#004400,#00ff88);height:10px;border-radius:4px;width:{{ (u.cnt / stats.closed_cnt * 100) | int if stats.closed_cnt > 0 else 0 }}%"></div></div>
          </div>
          {% endfor %}
        </div>
        {% endif %}
      </div>
    </div>
  </div>
"""
    
    insert_after = insert_pos + len(main_grid_marker)
    content = content[:insert_after] + new_section + content[insert_after:]
    print("底部结案统计区域已添加!")
else:
    print("未找到main-grid标记")

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("完成!")
