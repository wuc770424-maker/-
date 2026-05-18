import sqlite3
db = sqlite3.connect('E:/case1.2/cases.db')
db.row_factory = sqlite3.Row

# 查看刚才插入的数据
rows = db.execute("SELECT id, username, role, unit FROM users WHERE username IN ('张伟','王磊','刘洋','陈刚','赵鹏','孙涛')").fetchall()
for r in rows:
    print(f"id={r['id']} username={r['username']} role={r['role']} unit={r['unit']}")

# 删除办案一组下刚才插入的这6个（保留原有的办案一组账号）
db.execute("DELETE FROM users WHERE username IN ('张伟','王磊','刘洋','陈刚','赵鹏','孙涛') AND unit='办案一组'")
print('已清理')

db.commit()
db.close()
