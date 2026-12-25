"""TASK-FIND-001 真实 HTTP 探针（真实库副本 + 迁移到 0028 + 真实 uvicorn + 真实 JWT）

验证内容：
1. 未登录读 /api/v1/findings = 401；
2. 项目 A 红方成员只看到自己项目的发现项，计数与条目自洽（不补默认值）；
3. 详情带真实历史事件（created / reproduced）与 allowed_transitions；
4. 跨项目按编号探测详情 = 404（不泄露存在性）；
5. 红方 PATCH 合法流转 = 200，状态与事件真实落库；非法流转 = 422；
6. 观察方 PATCH = 403（中间件拦写），蓝方 PATCH = 404（缺 finding.manage）；
7. 无成员关系用户列表 = 403、详情 = 404；超级管理员可见两个项目的发现项；
8. tool_key / severity 过滤真实生效；
9. 副本库核对：findings / finding_events / audit_logs 均有真实写入，permissions=49。

用法（仓库根目录）：
    python scripts/audit/probe_find001_api.py
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE_DB = REPO / "test_database.db"
PORT = 8013
BASE = f"http://127.0.0.1:{PORT}/api/v1"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))


def wait_port(port: int, timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def request(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw.decode("utf-8", "ignore")
        return exc.code, payload


def main() -> int:
    if not SOURCE_DB.exists():
        print(f"缺少真实库副本源：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="find001-probe-"))
    db_copy = workdir / "probe.db"
    evidence_dir = workdir / "evidence"
    shutil.copy2(SOURCE_DB, db_copy)

    db_url = f"sqlite:///{db_copy.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "find001-probe-secret-" + "y" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0028", revision == "0028_findings_and_events", revision)

    from backend.core.security import create_access_token  # noqa: E402
    from backend.db.base import SessionLocal  # noqa: E402
    from backend.db.models import TestCampaigns, Users  # noqa: E402
    from backend.services.findings import record_findings  # noqa: E402

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    try:
        project_a = con.execute("SELECT id, campaign_id FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        if project_a is None or super_row is None:
            print("副本库缺少项目或超级管理员")
            return 2
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam'").fetchone()
        role_blue = con.execute("SELECT id FROM roles WHERE code='blueteam'").fetchone()
        role_obs = con.execute("SELECT id FROM roles WHERE code='observer'").fetchone()
        if not (role_red and role_blue and role_obs):
            print("缺少 redteam / blueteam / observer 角色种子")
            return 2

        def ensure_user(username: str) -> str:
            row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if row:
                return row["id"]
            uid = str(uuid.uuid4())
            con.execute(
                "INSERT INTO users (id, username, email, password_hash, is_superuser, is_active, role, permissions, date_joined)"
                " VALUES (?,?,?,?,0,1,'operator','[]',datetime('now'))",
                (uid, username, f"{username}@probe.local", "x"),
            )
            return uid

        member_id = ensure_user("find001-probe-red")
        blue_id = ensure_user("find001-probe-blue")
        observer_id = ensure_user("find001-probe-observer")
        outsider_id = ensure_user("find001-probe-outsider")
        for uid, rid in ((member_id, role_red["id"]), (blue_id, role_blue["id"]), (observer_id, role_obs["id"])):
            exists = con.execute(
                "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=? AND role_id=?",
                (project_a["id"], uid, rid),
            ).fetchone()
            if exists is None:
                con.execute(
                    "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, created_at, updated_at)"
                    " VALUES (?,?,?,?,1,datetime('now'),datetime('now'))",
                    (str(uuid.uuid4()), project_a["id"], uid, rid),
                )

        # 项目 B（副本库自建，仅用于跨项目隔离验证）
        pid_b = str(uuid.uuid4())
        code_b = f"PRJ-FIND001-B-{uuid.uuid4().hex[:6].upper()}"
        con.execute(
            "INSERT INTO test_campaigns (id, campaign_id, name, description, scope, status, created_by, created_at)"
            " VALUES (?,?,?,?,?,'planned',?,datetime('now'))",
            (pid_b, code_b, "FIND-001 隔离探针项目 B", "副本库自建，仅用于跨项目隔离验证", "{}", super_row["id"]),
        )
        con.commit()
        project_a_id = project_a["id"]
    finally:
        con.close()

    # 用真实服务写两条发现项（走 record_findings，不手写 SQL 造业务语义）
    db = SessionLocal()
    try:
        proj_a = db.get(TestCampaigns, project_a_id)
        proj_b = db.get(TestCampaigns, pid_b)
        actor = db.get(Users, member_id)
        created_a = record_findings(
            db,
            project=proj_a,
            tool_key="nmap",
            raw_findings=[
                {
                    "kind": "open_port",
                    "severity": "medium",
                    "summary": "开放端口 8020/tcp",
                    "subject": "127.0.0.1:8020",
                    "detail": "nmap 报告该端口处于 open 状态",
                    "recommendation": "确认是否需要对外暴露该端口",
                }
            ],
            execution_id="EXE-FIND001-A1",
            target_id="TGT-FIND001-A",
            tool_version="7.94",
            evidence_ids=["EV-FIND001-A1"],
            actor=actor,
        )
        record_findings(
            db,
            project=proj_a,
            tool_key="nmap",
            raw_findings=[
                {
                    "kind": "open_port",
                    "severity": "medium",
                    "summary": "开放端口 8020/tcp",
                    "subject": "127.0.0.1:8020",
                    "detail": "第二次扫描仍然开放",
                }
            ],
            execution_id="EXE-FIND001-A2",
            actor=actor,
        )
        record_findings(
            db,
            project=proj_b,
            tool_key="grype",
            raw_findings=[
                {
                    "kind": "dependency_vulnerability",
                    "severity": "high",
                    "summary": "CVE-2024-0001 出现在 lodash 4.17.20",
                    "subject": "lodash@4.17.20",
                }
            ],
            execution_id="EXE-FIND001-B1",
        )
        db.commit()
        finding_a_ref = created_a["persisted"][0]["finding_id"]
    finally:
        db.close()

    tokens = {
        "super": create_access_token(subject=super_row["id"]),
        "red": create_access_token(subject=member_id),
        "blue": create_access_token(subject=blue_id),
        "observer": create_access_token(subject=observer_id),
        "outsider": create_access_token(subject=outsider_id),
    }

    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_port(PORT, 90):
            print("uvicorn 启动失败，日志：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2

        status, _ = request("GET", "/findings")
        check("未登录读 /findings = 401", status == 401, status)

        status, listing = request("GET", "/findings", tokens["red"])
        items = (listing or {}).get("items") or []
        counts = (listing or {}).get("counts") or {}
        check("项目 A 红方读 /findings = 200", status == 200, status)
        check(
            "红方只看到自己项目的 1 条发现项（去重后）",
            len(items) == 1 and (items[0]["project_code"] == project_a["campaign_id"]),
            {"total": len(items), "codes": [i.get("project_code") for i in items]},
        )
        check(
            "去重与复现计数真实（occurrences=2、最近一次执行 EXE-FIND001-A2）",
            bool(items) and items[0]["occurrences"] == 2 and items[0]["execution_id"] == "EXE-FIND001-A2",
            {"occurrences": items[0]["occurrences"] if items else None, "execution_id": items[0]["execution_id"] if items else None},
        )
        check(
            "汇总与条目自洽（total=1、by_severity 合计=1）",
            counts.get("total") == 1 and sum((counts.get("by_severity") or {}).values()) == 1,
            counts,
        )
        finding_a_id = items[0]["finding_id"] if items else finding_a_ref

        status, detail = request("GET", f"/findings/{finding_a_id}", tokens["red"])
        events = (detail or {}).get("events") or []
        types = [ev["event_type"] for ev in events]
        check("红方读详情 = 200", status == 200, status)
        check(
            "详情带真实历史（created 与 reproduced 各 1 次）",
            types.count("created") == 1 and types.count("reproduced") == 1,
            types,
        )
        check(
            "详情给出白名单流转（open → triaged/accepted/fixed/ignored/false_positive）",
            sorted((detail or {}).get("allowed_transitions") or [])
            == ["accepted", "false_positive", "fixed", "ignored", "triaged"],
            (detail or {}).get("allowed_transitions"),
        )
        check("详情带证据引用", (detail or {}).get("evidence_ids") == ["EV-FIND001-A1"], (detail or {}).get("evidence_ids"))

        # 跨项目隔离：项目 B 的发现项对项目 A 成员不存在
        con = sqlite3.connect(db_copy)
        try:
            row_b = con.execute("SELECT finding_id FROM findings WHERE project_id=?", (pid_b,)).fetchone()
        finally:
            con.close()
        status, _ = request("GET", f"/findings/{row_b[0]}", tokens["red"])
        check("项目 A 成员按编号读项目 B 发现项 = 404", status == 404, status)

        # 合法流转
        status, patched = request(
            "PATCH", f"/findings/{finding_a_id}", tokens["red"], {"status": "triaged", "note": "确认端口确需对外开放"}
        )
        check("红方 PATCH 合法流转 = 200 且状态为 triaged", status == 200 and (patched or {}).get("status") == "triaged", {"status": status, "body": (patched or {}).get("status")})

        status, _ = request("PATCH", f"/findings/{finding_a_id}", tokens["red"], {"status": "verified"})
        check("非法流转 triaged → verified = 422", status == 422, status)

        status, _ = request("PATCH", f"/findings/{finding_a_id}", tokens["red"], {"status": "fixed", "assignee_id": "not-a-user"})
        check("不存在的处理人 = 422", status == 422, status)

        status, _ = request("PATCH", f"/findings/{finding_a_id}", tokens["observer"], {"status": "ignored"})
        check("观察方 PATCH = 403（中间件拦写）", status == 403, status)
        status, _ = request("PATCH", f"/findings/{finding_a_id}", tokens["blue"], {"status": "ignored"})
        check("蓝方 PATCH = 404（缺 finding.manage）", status == 404, status)

        status, _ = request("GET", "/findings", tokens["outsider"])
        check("无成员关系用户列表 = 403", status == 403, status)
        status, _ = request("GET", f"/findings/{finding_a_id}", tokens["outsider"])
        check("无成员关系用户详情 = 404", status == 404, status)

        status, super_list = request("GET", "/findings?limit=500", tokens["super"])
        codes = {i.get("project_code") for i in ((super_list or {}).get("items") or [])}
        check(
            "超级管理员可见两个项目的发现项",
            status == 200 and project_a["campaign_id"] in codes and code_b in codes,
            {"status": status, "codes": sorted(c for c in codes if c)},
        )

        status, filtered = request("GET", "/findings?tool_key=grype", tokens["super"])
        fitems = (filtered or {}).get("items") or []
        check("tool_key 过滤真实生效（grype 仅 1 条）", status == 200 and len(fitems) == 1 and fitems[0]["tool_key"] == "grype", len(fitems))

        status, by_sev = request("GET", "/findings?severity=high", tokens["super"])
        sitems = (by_sev or {}).get("items") or []
        check("severity 过滤真实生效（high 仅 1 条）", status == 200 and len(sitems) == 1, len(sitems))

        # 落库核对
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            f_count = con.execute("SELECT COUNT(*) FROM findings").fetchone()[0]
            status_a = con.execute("SELECT status FROM findings WHERE finding_id=?", (finding_a_id,)).fetchone()[0]
            ev_count = con.execute(
                "SELECT COUNT(*) FROM finding_events WHERE finding_pk=(SELECT id FROM findings WHERE finding_id=?)",
                (finding_a_id,),
            ).fetchone()[0]
            perm_count = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
            role_perm = con.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
            audits = con.execute("SELECT COUNT(*) FROM audit_log WHERE action='finding.update'").fetchone()[0]
        finally:
            con.close()
        check("副本库 findings = 2（项目 A/B 各 1）", f_count == 2, f_count)
        check("PATCH 后的状态真实落库（triaged）", status_a == "triaged", status_a)
        check("finding_events 已记录 created/reproduced/status_changed ≥3", ev_count >= 3, ev_count)
        check("permissions = 49 且 role_permissions = 100", perm_count == 49 and role_perm == 100, {"permissions": perm_count, "role_permissions": role_perm})
        check("audit_logs 记录 finding.update", audits >= 1, audits)

        # OpenAPI：4 个端点，只有 PATCH 是写
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/openapi.json", timeout=30) as resp:
            spec = json.loads(resp.read())
        paths = {p: sorted(m.upper() for m in ops) for p, ops in spec.get("paths", {}).items() if "/findings" in p}
        check(
            "OpenAPI 暴露 4 个 /findings 端点且只有 1 个写方法",
            len(paths) == 3
            and sum(len(v) for v in paths.values()) == 4
            and sum(1 for v in paths.values() for m in v if m != "GET") == 1,
            paths,
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    passed = sum(1 for c in CHECKS if c["ok"])
    failed = [c["name"] for c in CHECKS if not c["ok"]]
    print()
    print(json.dumps({"total": len(CHECKS), "passed": passed, "failed": failed, "workdir": str(workdir)}, ensure_ascii=False))
    print("RESULT " + ("PASS" if not failed else "FAIL"))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
