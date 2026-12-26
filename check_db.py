import sqlite3
conn = sqlite3.connect('test_database.db')
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
print('Tables:', [t[0] for t in tables])
try:
    cursor.execute('SELECT * FROM users')
    users = cursor.fetchall()
    print('\nUsers:')
    for u in users:
        print(u)
except Exception as e:
    print('Users table error:', e)
conn.close()