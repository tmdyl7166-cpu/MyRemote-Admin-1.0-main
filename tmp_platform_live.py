"""真机核对 /api/v1/platform/* ：真实 HTTP + 真实库，打印关键数字并把 token 落盘给浏览器用。"""

import json
import sqlite3
import urllib.request

from backend.core.security import create_access_token

conn = sqlite3.connect("test_database.db")
row = conn.execute("select id, username, is_superuser from users where username='yeling'").fetchone()
print("user:", row)
user_id, username, is_superuser = row
token = create_access_token(subject=user_id)
open("p2c_token.txt", "w", encoding="utf-8").write(token)

base = "http://127.0.0.1:8011/api/v1/platform"


def get(path):
    req = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


status, catalog = get("/catalog")
print("catalog status:", status)
print("viewer:", catalog["viewer_workspaces"], "| modules:", catalog["summary"]["module_total"])
print("status_counts:", catalog["summary"]["status_counts"])
print(
    "endpoints: declared=%s registered=%s | tables: declared=%s present=%s"
    % (
        catalog["summary"]["endpoints_declared"],
        catalog["summary"]["endpoints_registered"],
        catalog["summary"]["tables_declared"],
        catalog["summary"]["tables_present"],
    )
)
print("registry active:", catalog["registry"]["active_endpoints"])
for ws in catalog["workspaces"]:
    print("  ws", ws["key"], ws["module_total"], "verified", ws["verified_total"], "planned", ws["planned_total"])

status, matrix = get("/api-matrix")
print("matrix status:", status, matrix["summary"])
print("platform endpoints in matrix:", [r["identity"] for r in matrix["rows"] if "/platform/" in r["path"]])

# 观察方视角：同一接口只能看到观察方工作台
obs = conn.execute("select id, username from users where username='yeling-view'").fetchone()
if obs:
    obs_token = create_access_token(subject=obs[0])
    req = urllib.request.Request(base + "/catalog", headers={"Authorization": f"Bearer {obs_token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obs_catalog = json.loads(resp.read().decode("utf-8"))
    print("observer viewer_workspaces:", obs_catalog["viewer_workspaces"], "| modules:", obs_catalog["summary"]["module_total"])
    print("observer note:", obs_catalog["viewer_note"])
