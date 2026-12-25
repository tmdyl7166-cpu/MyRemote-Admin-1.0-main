"""真机核对远程靶场：真实 HTTP 调用 + 真实连通检查（不造假数据）。

- 用真实前端地址 http://127.0.0.1:5173 建目标并检查，应 REACHABLE 且带真实 HTTP 状态；
- 用关闭端口 http://127.0.0.1:1 建目标并检查，应 UNREACHABLE；
- 对真实项目 ACC-CONSOLE-001（scope.targets 为空）跑授权判定，应转人工审核；
- 观察方摘要由后端按真实记录生成；
- 打印 range_targets / range_checks / audit_log 真实行数，证明写入落地。
"""

import json
import sqlite3
import urllib.error
import urllib.request

from backend.core.security import create_access_token

conn = sqlite3.connect("test_database.db")
user_id, username = conn.execute("select id, username from users where username='yeling'").fetchone()
token = create_access_token(subject=user_id)
open("p2e_token.txt", "w", encoding="utf-8").write(token)
print("user:", username, "token_len:", len(token))

BASE = "http://127.0.0.1:8011/api/v1"


def call(path, body=None, method=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


print("\n== 1. 总览 ==")
status, overview = call("/range/overview")
print("status:", status, "| targets:", overview.get("total_targets"), "| active:", (overview.get("active_target") or {}).get("target_ref"))

print("\n== 2. 建真实目标（本机前端）==")
status, live = call(
    "/range/targets",
    {
        "name": "本机前端站点",
        "address": "http://127.0.0.1:5173",
        "target_type": "website",
        "project_id": "ACC-CONSOLE-001",
        "environment_note": "本机 vite 开发站点，仅用于连通检查演示",
        "authorization_scope": {"status": "authorized", "targets": ["127.0.0.1"], "expires_at": "2027-06-30"},
    },
)
print("status:", status, "| ref:", live.get("target_ref"), "| conn:", live.get("connection_status"), "| project:", live.get("project_id"))

print("\n== 3. 真实连通检查（DNS→TCP→HTTP）==")
status, checked = call(f"/range/targets/{live['target_ref']}/check", method="POST")
chk = checked.get("check", {})
print("status:", status, "| check:", chk.get("status"), "| ms:", chk.get("duration_ms"))
print("  dns:", chk.get("dns"))
print("  tcp:", chk.get("tcp"))
print("  http:", {k: chk.get("http", {}).get(k) for k in ("status_code", "server", "body_sample_bytes", "title")})
print("  target conn:", checked.get("target", {}).get("connection_status"))

print("\n== 4. 关闭端口必须判失败 ==")
status, dead = call("/range/targets", {"name": "关闭端口对照", "address": "http://127.0.0.1:1", "target_type": "ip"})
status, dead_checked = call(f"/range/targets/{dead['target_ref']}/check", method="POST")
print("status:", status, "| check:", dead_checked.get("check", {}).get("status"), "| error:", dead_checked.get("check", {}).get("error"))

print("\n== 5. 授权判定（真实项目 ACC-CONSOLE-001，scope.targets 为空）==")
status, auth = call(f"/range/targets/{live['target_ref']}/authorize", method="POST")
print("status:", status)
print("  target_level:", auth.get("target_level"), "| policy:", auth.get("policy_decision"), "| conclusion:", auth.get("conclusion"))
print("  writes_performed:", auth.get("writes_performed"), "| reasons:", auth.get("reasons"))

print("\n== 6. 观察方摘要（后端真实生成）==")
status, summary = call("/range/observer-summary")
print("status:", status, "| counts:", summary.get("counts"))
for line in summary.get("sentences", []):
    print("  -", line)

print("\n== 7. 真库行数 ==")
for table in ("range_targets", "range_checks"):
    print(" ", table, conn.execute(f"select count(*) from {table}").fetchone()[0])
print("  audit_log range.* :", conn.execute("select count(*) from audit_log where action like 'range.%'").fetchone()[0])
for row in conn.execute("select action, target_ref, risk, created_at from audit_log where action like 'range.%' order by created_at desc limit 6"):
    print("   ", row)
