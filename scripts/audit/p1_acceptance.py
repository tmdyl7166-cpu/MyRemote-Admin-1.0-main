r"""P1 真机验收：对**已经在跑的真实后端**（默认 127.0.0.1:8011、仓库根 test_database.db）取证。

只做只读调用 + 一次可回滚的限制写操作（写入原值），不碰用户数据、不改业务配置。
产物：docs/status/developer-center-p1-acceptance.json

用法：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\p1_acceptance.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8011"
OUT = ROOT / "docs" / "status" / "developer-center-p1-acceptance.json"


def issue_token() -> str:
    """用本机真实库里的超级管理员签发一个短期令牌（不读取也不落盘任何密码）。"""
    sys.path.insert(0, str(ROOT))
    from backend.core.security import create_access_token
    from backend.db.base import SessionLocal
    from backend.db.models import Users

    db = SessionLocal()
    try:
        user = db.query(Users).filter(Users.is_superuser.is_(True), Users.is_active.is_(True)).first()
        if user is None:
            raise SystemExit("没有可用的超级管理员账号")
        return create_access_token(subject=user.id), user.username
    finally:
        db.close()


def main() -> int:
    token, username = issue_token()
    headers = {"Authorization": f"Bearer {token}"}
    evidence: dict = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "base_url": BASE,
        "actor": username,
        "steps": [],
    }

    with httpx.Client(base_url=BASE, timeout=20.0) as client:
        health = client.get("/api/v1/health")
        evidence["steps"].append({"step": "health", "status": health.status_code, "body": health.json()})

        overview = client.get("/api/v1/developer-center/overview", headers=headers)
        evidence["steps"].append(
            {"step": "overview", "status": overview.status_code, "body": overview.json()}
        )
        if overview.status_code != 200:
            OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
            print("overview failed", overview.status_code, overview.text[:400])
            return 1

        registry = overview.json()["registry"]
        endpoints = client.get("/api/v1/developer-center/endpoints?limit=3", headers=headers)
        evidence["steps"].append(
            {
                "step": "endpoints(limit=3)",
                "status": endpoints.status_code,
                "total": endpoints.json().get("total"),
                "items": endpoints.json().get("items"),
            }
        )

        # 触发一次真实业务调用（只读），用于证明 api_calls 有真实数据源
        limits = client.get("/api/v1/admin/limits", headers={**headers, "X-Request-ID": "p1-acceptance-read"})
        evidence["steps"].append({"step": "admin.get_limits", "status": limits.status_code, "x_request_id": limits.headers.get("x-request-id")})

        # 写回当前值（幂等、可回滚）：用于证明 audit_log 在真实库落一条结构化记录
        current = {item["key"]: item["value"] for item in limits.json()["items"]}
        target_key = "maintenance.read_only"
        patch = client.patch(
            "/api/v1/admin/limits",
            json={"values": {target_key: current[target_key]}},
            headers=headers,
        )
        evidence["steps"].append({"step": "admin.patch_limits(same-value)", "status": patch.status_code})

        calls = client.get("/api/v1/developer-center/calls?limit=5", headers=headers)
        evidence["steps"].append({"step": "calls(limit=5)", "status": calls.status_code, "body": calls.json()})

        audits = client.get("/api/v1/developer-center/audit?limit=5", headers=headers)
        evidence["steps"].append({"step": "audit(limit=5)", "status": audits.status_code, "body": audits.json()})

        after = client.get("/api/v1/developer-center/overview", headers=headers)
        evidence["steps"].append({"step": "overview(after)", "status": after.status_code, "counters": {
            "registry": after.json()["registry"]["endpoint_total"],
            "unique_paths": after.json()["registry"]["unique_paths"],
            "calls_total": after.json()["calls"]["total"],
            "audit_total": after.json()["audit"]["total"],
            "call_write_failures": after.json()["observability"]["call_write_failures"],
            "audit_write_failures": after.json()["observability"]["audit_write_failures"],
        }})

    checks = {
        "endpoint_total_is_148": registry["endpoint_total"] == 148,
        "unique_paths_is_124": registry["unique_paths"] == 124,
        "no_unknown_auth": registry["unknown_auth"] == 0,
        "x_request_id_echoed": evidence["steps"][3].get("x_request_id") == "p1-acceptance-read",
        "call_rows_present": (calls.json().get("total") or 0) > 0,
        "audit_rows_present": (audits.json().get("total") or 0) > 0,
        "no_write_failures": evidence["steps"][-1]["counters"]["call_write_failures"] == 0
        and evidence["steps"][-1]["counters"]["audit_write_failures"] == 0,
    }
    evidence["checks"] = checks
    evidence["result"] = "PASS" if all(checks.values()) else "FAIL"
    OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print("result:", evidence["result"])
    print("evidence:", OUT)
    return 0 if evidence["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

