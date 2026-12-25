import sqlite3
c = sqlite3.connect("test_database.db")
print("tables", c.execute("select count(*) from sqlite_master where type='table'").fetchone()[0])
print("records", c.execute("select count(*) from info_capability_records").fetchone()[0])
print("cols", len(c.execute("pragma table_info(info_capability_records)").fetchall()))
