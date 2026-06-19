import sqlite3
c = sqlite3.connect('certvision.db')
cursor = c.cursor()
cursor.execute("SELECT error_msg FROM certificates WHERE status='error'")
for row in cursor.fetchall()[-5:]:
    print("ERROR MSG:", row[0])
