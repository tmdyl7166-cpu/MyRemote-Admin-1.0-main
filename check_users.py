import sqlite3
conn = sqlite3.connect('/workspaces/MyRemote-Admin-1.0-main/test_database.db')
cursor = conn.cursor()
cursor.execute('SELECT id, username, email, is_superuser, is_active, role FROM users')
users = cursor.fetchall()
print('Users count:', len(users))
for u in users:
    print(u)
conn.close()