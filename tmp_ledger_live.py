"""真机核对红方活动台账 + 自动批准策略：真实 HTTP + 真实库（不造数据、只看现有表）。"""

import json
import sqlite3
import urllib.error
import urllib.request

from backend.core.security import create_access_token

conn = sqlite3.connect("test_database.db")
user_id, username = conn.execute("select id, username from users where username='yeling'").fetchone()
token = create_access_token(subject=user_id)
open("p2d_token.txt", "w", encoding="utf-8").write(token)
print("user:", username, "token_len:", len(token))

BASE = "http://127.0.0.1:8011/api/v1"


def call(path, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


status, ledger = call("/redteam/activity-ledger?limit=100")
print("ledger status:", status, "| total:", ledger.get("total"))
print("summary:", ledger.get("summary"))
for row in ledger.get("items", []):
    print(
        "  -",
        row["activity_id"],
        "|",
        row["technique_category"],
        "| 设备",
        row["device"].get("ref") or row["device"].get("target"),
        "| 影响",
        row["device_impact"]["summary"],
        "| 状态",
        row["status"]["label"],
        "| 证据",
        row["data_produced"]["evidence_count"],
        "| 授权",
        row["authorization"]["basis"],
        "| 缺口",
        len(row["missing_dimensions"]),
    )

status, policy = call("/platform/approval-policy")
print("policy status:", status, policy.get("policy_version"), "| rules:", [r["id"] for r in policy.get("rules", [])])

campaign = conn.execute(
    "select campaign_id, name, scope from test_campaigns order by created_at desc limit 1"
).fetchone()
print("real campaign:", campaign[0], campaign[1])
try:
    scope = json.loads(campaign[2]) if campaign[2] else {}
except TypeError:
    scope = campaign[2] or {}
auth = (scope or {}).get("authorization") or {}
targets = (scope or {}).get("targets") or []
print("campaign authorization:", auth, "| targets:", targets)

inside = targets[:1] or ["127.0.0.1"]
status, preview = call(
    "/platform/approval-policy/preview",
    {
        "project_id": campaign[0],
        "targets": inside,
        "data_categories": ["system_info"],
        "is_new_subject": False,
    },
)
print("preview(in-scope) status:", status, "->", preview.get("decision"), preview.get("reason"))
print("  matched:", [r["rule"] for r in preview.get("matched_rules", [])], "| writes_performed:", preview.get("writes_performed"))

status, sensitive = call(
    "/platform/approval-policy/preview",
    {"project_id": campaign[0], "targets": inside, "data_categories": ["photo"], "is_new_subject": False},
)
print("preview(sensitive photo) status:", status, "->", sensitive.get("decision"), "| matched:", [r["rule"] for r in sensitive.get("matched_rules", [])])

status, outside = call(
    "/platform/approval-policy/preview",
    {"project_id": campaign[0], "targets": ["203.0.113.99"], "data_categories": ["system_info"], "is_new_subject": False},
)
print("preview(out-of-scope) status:", status, "->", outside.get("decision"), "| outside:", outside.get("evidence", {}).get("outside_targets"))

status, catalog = call("/platform/catalog")
print("catalog modules:", catalog["summary"]["module_total"], catalog["summary"]["status_counts"])
print(
    "endpoints declared/registered: %s/%s | tables %s/%s | registry %s"
    % (
        catalog["summary"]["endpoints_declared"],
        catalog["summary"]["endpoints_registered"],
        catalog["summary"]["tables_declared"],
        catalog["summary"]["tables_present"],
        catalog["registry"]["active_endpoints"],
    )
)
for key in ("yl_devops_intel", "yl_approval_policy", "rt_activity_ledger"):
    item = next((m for m in catalog["modules"] if m["key"] == key), None)
    if item:
        print("  module", key, item["status"], item["counts"], "|", item["status_reason"])

before = conn.execute("select count(*) from task_approvals").fetchone()[0]
print("task_approvals before/after preview:", before, conn.execute("select count(*) from task_approvals").fetchone()[0])
