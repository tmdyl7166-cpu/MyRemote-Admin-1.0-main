"""临时校验：0020 在副本库上可降级、可再升级（不触碰仓库真实库）。"""

import os
import sqlite3

from alembic import command

from backend.db.migrate import build_alembic_config, current_revision

cfg = build_alembic_config()
target = r"C:\\Users\\Y\\AppData\\Local\\Temp\\p1-downgrade-test.db"

print("before:", current_revision())
command.downgrade(cfg, "0019_recon_cookie_redirect")
print("after downgrade:", current_revision())
con = sqlite3.connect(target)
names = {row[0] for row in con.execute("select name from sqlite_master where type='table'")}
print("dropped:", not ({"api_endpoints", "api_calls", "audit_log"} & names))
con.close()

command.upgrade(cfg, "head")
print("after upgrade:", current_revision())
con = sqlite3.connect(target)
names = {row[0] for row in con.execute("select name from sqlite_master where type='table'")}
print("recreated:", {"api_endpoints", "api_calls", "audit_log"} <= names)
print("endpoint rows:", con.execute("select count(*) from api_endpoints").fetchone()[0])
print("calls rows:", con.execute("select count(*) from api_calls").fetchone()[0])
print("audit rows:", con.execute("select count(*) from audit_log").fetchone()[0])
con.close()

