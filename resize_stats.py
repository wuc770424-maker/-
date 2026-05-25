# -*- coding: utf-8 -*-
import re

with open("F:/CASE1.6/templates/command_stats.html", "r", encoding="utf-8") as f:
    content = f.read()

# 放大关键尺寸
replacements = [
    # KPI 数字 (1.8rem -> 2.4rem)
    (".kv{font-size:1.8rem", ".kv{font-size:2.4rem"),
    # KPI 标签 (0.63rem -> 0.85rem)
    (".kpi-card .kl{font-size:.63rem", ".kpi-card .kl{font-size:.85rem"),
    # 页头标题 (1.7rem -> 2.2rem)
    (".screen-header h1{font-size:1.7rem", ".screen-header h1{font-size:2.2rem"),
    # 副标题 (0.7rem -> 0.9rem)
    (".screen-header .sub{font-size:.7rem", ".screen-header .sub{font-size:.9rem"),
    # 筛选栏 (0.7rem -> 0.85rem)
    (".filter-bar label{font-size:.7rem", ".filter-bar label{font-size:.85rem"),
    # 面板标题 (0.65rem -> 0.85rem)
    (".tech-panel .pt{font-size:.65rem", ".tech-panel .pt{font-size:.85rem"),
    # 地点名称 (0.62rem -> 0.8rem)
    (".loc-name{font-size:.62rem", ".loc-name{font-size:.8rem"),
    # 地点项目 (0.62rem -> 0.8rem)
    (".loc-item{font-size:.62rem", ".loc-item{font-size:.8rem"),
    # 选择框 (0.72rem -> 0.85rem)
    (".fc{font-size:.72rem", ".fc{font-size:.85rem"),
    # 按钮 (0.7rem -> 0.85rem)
    (".bdim{font-size:.7rem", ".bdim{font-size:.85rem"),
    # 技术按钮
    (".btech{font-size:.7rem", ".btech{font-size:.85rem"),
    # 返回按钮
    (".bback{font-size:.7rem", ".bback{font-size:.85rem"),
    # 导航链接 (13px -> 15px)
    (".sidebar .nav-link{color:#6a9abe;font-size:13px", ".sidebar .nav-link{color:#6a9abe;font-size:15px"),
    # 侧边栏标题 (17px -> 18px)
    (".sidebar h5{font-size:17px", ".sidebar h5{font-size:18px"),
    # 表格数据 (0.65rem -> 0.8rem)
    (".dt-table td,.dt-table th{font-size:.65rem", ".dt-table td,.dt-table th{font-size:.8rem"),
    # 单位明细标签
    (".hbl{font-size:.63rem", ".hbl{font-size:.82rem"),
    # 单位明细数值 (1rem -> 1.2rem)
    (".hbv{font-size:1rem", ".hbv{font-size:1.2rem"),
    # 底部文字 (0.68rem -> 0.82rem)
    (".sidebar .sb-footer{font-size:.68rem", ".sidebar .sb-footer{font-size:.82rem"),
    # 实时时间 (0.7rem -> 0.85rem)
    (".screen-header .realtime{font-size:.7rem", ".screen-header .realtime{font-size:.85rem"),
    # 额外小字
    (".ks{font-size:.55rem", ".ks{font-size:.7rem"),
    # 副标题
    (".hdr-right{font-size:.7rem", ".hdr-right{font-size:.85rem"),
    # 类型列表
    ("font-size:.63rem;\" id=\"typeList", "font-size:.8rem;\" id=\"typeList"),
]

count = 0
for old, new in replacements:
    if old in content:
        content = content.replace(old, new)
        count += 1

with open("F:/CASE1.6/templates/command_stats.html", "w", encoding="utf-8") as f:
    f.write(content)

print("替换完成! 共 %s 处" % count)
