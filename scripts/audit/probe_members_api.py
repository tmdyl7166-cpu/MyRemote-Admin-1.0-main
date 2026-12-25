r"""真实库 API 探针：验证前端「项目成员与角色」页消费的全部接口在真实数据上可用（只读，不写库）。

只发 GET 请求，不写库。用法：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe probe_members_api.py
"""

import json
import sys

from fastapi.testclient import TestClient

from backend.core.security import create_access_token
from backend.db.models import Users
from backend.db.session import SessionLocal
from backend.main import app


def main() -> int:
    db = SessionLocal()
    try:
        admin = db.query(Users).filter(Users.username == "yeling").first()
        if admin is None or not admin.is_superuser:
            print("FAIL: 真实库没有超管 yeling")
            return 1
        plain = db.query(Users).filter(Users.username == "yeling-user").first()
        observer = db.query(Users).filter(Users.username == "yeling-view").first()
    finally:
        db.close()

    client = TestClient(app)
    admin_headers = {"Authorization": f"Bearer {create_access_token(str(admin.id))}"}

    checks = [
        ("GET", "/api/v1/admin/roles", admin_headers),
        ("GET", "/api/v1/admin/members", admin_headers),
        ("GET", "/api/v1/admin/project-scope/unassigned", admin_headers),
        ("GET", "/api/v1/admin/project-scope/handover", admin_headers),
        ("GET", "/api/v1/developer-center/audit?action=member&limit=50", admin_headers),
    ]

    failures = 0
    for method, path, headers in checks:
        resp = client.request(method, path, headers=headers)
        ok = resp.status_code == 200
        print(f"{'PASS' if ok else 'FAIL'} {method} {path} -> {resp.status_code}")
        if ok:
            body = resp.json()
            if isinstance(body, dict):
                if "items" in body:
                    print(f"      items={len(body['items'])} total={body.get('total')}")
                for key in ("scope_note", "policy", "auto_assignment", "note"):
                    if key in body:
                        print(f"      {key}={str(body[key])[:60]}")
            if "groups" in body:
                for g in body["groups"]:
                    print(f"      group {g['resource']}: unassigned={g['unassigned']}")
        else:
            failures += 1
            print(f"      body={resp.text[:300]}")

    # 非管理员必须拿到真实 403（前端据此展示 403 状态）
    for label, user in (("operator", plain), ("observer", observer)):
        if user is None:
            print(f"SKIP {label} 账号不存在")
            continue
        headers = {"Authorization": f"Bearer {create_access_token(str(user.id))}"}
        for path in ("/api/v1/admin/members", "/api/v1/admin/project-scope/unassigned"):
            resp = client.get(path, headers=headers)
            ok = resp.status_code == 403
            if not ok:
                failures += 1
            print(f"{'PASS' if ok else 'FAIL'} {label} {path} -> {resp.status_code} {resp.text[:120]}")

    print("\nRESULT", "PASS" if failures == 0 else f"FAIL({failures})")
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
