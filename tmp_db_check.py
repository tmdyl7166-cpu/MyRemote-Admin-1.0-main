import sqlite3
c=sqlite3.connect("test_database.db")
for r in c.execute("select endpoint_identity, method, path, normalized_path from api_endpoints where path like '%tasks%' limit 6"):
    print(repr(r))
c.close()
