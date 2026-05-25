import sqlite3
conn = sqlite3.connect('F:/CASE1.6/cases.db')
c = conn.cursor()
c.execute('SELECT COUNT(*) FROM incidents')
print('incidents: ' + str(c.fetchone()[0]))
c.execute('SELECT COUNT(*) FROM cases')
print('cases: ' + str(c.fetchone()[0]))
conn.close()

