import sqlite3

conn = sqlite3.connect("test_database.db")
names = [row[0] for row in conn.execute("select name from sqlite_master where type='table' order by name")]
keys = ("analysis", "content", "crawler", "capabilit", "attack", "probe", "tool")
print([n for n in names if any(k in n for k in keys)])
