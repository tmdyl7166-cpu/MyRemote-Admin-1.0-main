import sqlite3
c=sqlite3.connect("test_database.db")
print(c.execute("select count(*) from users").fetchone())
for r in c.execute("select username, role, is_superuser, is_active, display_name from users order by username"):
    print(r)
print("campaigns", c.execute("select count(*) from test_campaigns").fetchone())
print("approvals", c.execute("select count(*) from task_approvals").fetchone())
print("evidence", c.execute("select count(*) from evidence_records").fetchone())
print("lab_devices", c.execute("select count(*) from lab_devices").fetchone())
c.close()
