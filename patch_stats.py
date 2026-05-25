import sys
sys.path.insert(0, "F:/CASE1.6")

with open("F:/CASE1.6/stats_bp.py", "r", encoding="utf-8") as f:
    content = f.read()

# Add debug print before the closed_stats query
old = """    # ====== \u6a21\u57574\uff1a\u73b0\u573a\u5904\u7406\u7ed3\u6848\u7edf\u8ba1 ======
    if date_filter:
        closed_stats = db.execute(f\"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = \'closed\' {date_filter}\", date_params).fetchone()[\'cnt\']
        total_incidents = db.execute(f\"SELECT COUNT(*) as cnt FROM incidents WHERE 1=1 {date_filter}\", date_params).fetchone()[\'cnt\']
    else:
        closed_stats = db.execute(\"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = \'closed\'\").fetchone()[\'cnt\']
        total_incidents = db.execute(\'SELECT COUNT(*) as cnt FROM incidents\').fetchone()[\'cnt\']"""

new = """    # ====== \u6a21\u57574\uff1a\u73b0\u573a\u5904\u7406\u7ed3\u6848\u7edf\u8ba1 ======
    if date_filter:
        closed_stats = db.execute(f\"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = \'closed\' {date_filter}\", date_params).fetchone()[\'cnt\']
        total_incidents = db.execute(f\"SELECT COUNT(*) as cnt FROM incidents WHERE 1=1 {date_filter}\", date_params).fetchone()[\'cnt\']
    else:
        try:
            debug_total = db.execute(\'SELECT COUNT(*) as cnt FROM incidents\').fetchone()[\'cnt\']
            debug_closed = db.execute(\"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = \'closed\'\").fetchone()[\'cnt\']
            print(f\"[DEBUG] total_incidents={debug_total}, closed_stats={debug_closed}\", flush=True)
        except Exception as debug_e:
            print(f\"[DEBUG ERROR] {debug_e}\", flush=True)
        closed_stats = db.execute(\"SELECT COUNT(*) as cnt FROM incidents WHERE case_status = \'closed\'\").fetchone()[\'cnt\']
        total_incidents = db.execute(\'SELECT COUNT(*) as cnt FROM incidents\').fetchone()[\'cnt\']"""

if old in content:
    content = content.replace(old, new)
    with open("F:/CASE1.6/stats_bp.py", "w", encoding="utf-8") as f:
        f.write(content)
    print("Debug print added!")
else:
    print("Pattern not found!")
