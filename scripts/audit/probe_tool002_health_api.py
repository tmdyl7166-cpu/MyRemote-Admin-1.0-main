"""TASK-TOOL-002 真实 HTTP 探针（真实库副本 + 迁移到 0029 + 真实 uvicorn + 真实 JWT）

验证内容：
1. 未登录 GET /api/v1/tools/health-checks = 401；
2. 红方成员读历史 = 200（tool.read），触发检查 = 403（缺 tool.manage）；
3. 超管单工具检查 = 200，本机未装 nmap → NOT_INSTALLED / ready=false / blocked_at=installation；
4. 同一工具再检查一次 → 结果无变化时 changes 必须为空（不伪造差异）；
5. 全量检查 = 覆盖 /tools/lifecycle 中每一个工具（同源清单）；
6. 未知工具 = 404；
7. 汇总只基于真实记录：missing 含 nmap、last_checked_at 非空、counts 与条目自洽；
8. 副本库核对：tool_health_checks 行数与响应一致、audit_log 有 tool.health_check、permissions 仍 49；
9. OpenAPI 暴露 /tools/health-checks 的 GET + POST。

用法（仓库根目录）：
    python scripts/audit/probe_tool002_health_api.py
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
PORT = 8014
BASE = f"http://127.0.0.1:{PORT}/api/v1"
HEAD = "0029_tool_health_checks"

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
        with urllib.request.urlopen(req, timeout=180) as resp:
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

    workdir = Path(tempfile.mkdtemp(prefix="tool002-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(workdir / "evidence")
    os.environ.setdefault("SECRET_KEY", "tool002-probe-secret-" + "z" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0029", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402
    from backend.services import tool_lifecycle  # noqa: E402
    from backend.db.base import SessionLocal  # noqa: E402

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    try:
        project = con.execute("SELECT id, campaign_id FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam'").fetchone()
        if project is None or super_row is None or role_red is None:
            print("副本库缺少项目 / 超级管理员 / redteam 角色")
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

        red_id = ensure_user("tool002-probe-red")
        exists = con.execute(
            "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=? AND role_id=?",
            (project["id"], red_id, role_red["id"]),
        ).fetchone()
        if exists is None:
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, created_at, updated_at)"
                " VALUES (?,?,?,?,1,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), project["id"], red_id, role_red["id"]),
            )
        con.commit()
    finally:
        con.close()

    db = SessionLocal()
    try:
        expected_tools = [item["tool_key"] for item in tool_lifecycle.list_lifecycles(db)["items"]]
    finally:
        db.close()

    tokens = {
        "super": create_access_token(subject=super_row["id"]),
        "red": create_access_token(subject=red_id),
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

        status, _ = request("GET", "/tools/health-checks")
        check("未登录读历史 = 401", status == 401, status)

        status, _ = request("GET", "/tools/health-checks", tokens["red"])
        check("红方成员读历史 = 200（tool.read）", status == 200, status)

        status, _ = request("POST", "/tools/health-checks", tokens["red"], {"tool_key": "nmap"})
        check("红方触发检查 = 403（缺 tool.manage）", status == 403, status)

        status, first = request("POST", "/tools/health-checks", tokens["super"], {"tool_key": "nmap", "check_type": "manual"})
        row1 = ((first or {}).get("checks") or [{}])[0]
        check("超管单工具检查 = 200", status == 200 and (first or {}).get("total") == 1, status)
        check(
            "本机未装 nmap 时如实记录 NOT_INSTALLED / ready=false / blocked_at=installation",
            row1.get("installation_status") == "NOT_INSTALLED"
            and row1.get("ready") is False
            and row1.get("blocked_at") == "installation"
            and bool(row1.get("detail")),
            {k: row1.get(k) for k in ("installation_status", "ready", "blocked_at", "version")},
        )
        check("检查有真实耗时与触发者", (row1.get("duration_ms") or -1) >= 0 and row1.get("actor_name") is not None, row1.get("actor_name"))
        check("适配器阶段真实（nmap 有适配器 → ADAPTER_READY）", row1.get("adapter_status") == "ADAPTER_READY", row1.get("adapter_status"))

        status, second = request("POST", "/tools/health-checks", tokens["super"], {"tool_key": "nmap", "check_type": "manual"})
        row2 = ((second or {}).get("checks") or [{}])[0]
        check(
            "同状态再次检查不伪造差异（changes 为空）",
            status == 200 and row2.get("check_ref") != row1.get("check_ref") and not (row2.get("changes") or {}),
            {"ref1": row1.get("check_ref"), "ref2": row2.get("check_ref"), "changes": row2.get("changes")},
        )

        status, allres = request("POST", "/tools/health-checks", tokens["super"], {"check_type": "scheduled"})
        body = allres or {}
        checked_keys = [c.get("tool_key") for c in body.get("checks") or []]
        check("全量检查成功", status == 200, status)
        check(
            "全量检查覆盖 /tools/lifecycle 的每个工具（同源）",
            checked_keys == expected_tools and len(expected_tools) >= 30,
            {"expected": len(expected_tools), "checked": len(checked_keys)},
        )
        check(
            "全量检查的 check_type 为 scheduled",
            all(c.get("check_type") == "scheduled" for c in body.get("checks") or []),
            {c.get("check_type") for c in body.get("checks") or []},
        )
        sched_nmap = next((c.get("check_ref") for c in body.get("checks") or [] if c.get("tool_key") == "nmap"), None)
        check("全量检查也覆盖 nmap（同源清单不留空洞）", bool(sched_nmap), sched_nmap)

        status, _ = request("POST", "/tools/health-checks", tokens["super"], {"tool_key": "not-a-real-tool"})
        check("未知工具 = 404", status == 404, status)

        status, listing = request("GET", "/tools/health-checks?limit=500", tokens["super"])
        payload = listing or {}
        summary = payload.get("summary") or {}
        check(
            "历史列表与汇总自洽（total == len(items) == checks_total）",
            status == 200
            and payload.get("total") == len(payload.get("items") or [])
            and summary.get("checks_total") == payload.get("total"),
            {"total": payload.get("total"), "checks_total": summary.get("checks_total")},
        )
        check("汇总真实统计已检查工具数", summary.get("tools_checked") == len(expected_tools), summary.get("tools_checked"))
        check("本机缺失工具进 missing（含 nmap）", "nmap" in (summary.get("missing") or []), summary.get("missing"))
        check("最近检查时间来自真实记录", bool(summary.get("last_checked_at")), summary.get("last_checked_at"))
        check(
            "latest 里 nmap 取到最新一条（全量检查写入的那条）",
            (payload.get("latest") or {}).get("nmap", {}).get("check_ref") == sched_nmap,
            {"latest": (payload.get("latest") or {}).get("nmap", {}).get("check_ref"), "scheduled": sched_nmap},
        )

        status, filtered = request("GET", "/tools/health-checks?tool_key=nmap&limit=10", tokens["super"])
        fitems = (filtered or {}).get("items") or []
        check("tool_key 过滤真实生效（只有 nmap，且≥2 条）", status == 200 and fitems and all(i["tool_key"] == "nmap" for i in fitems) and len(fitems) >= 2, len(fitems))

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute("SELECT COUNT(*) FROM tool_health_checks").fetchone()[0]
            audits = con.execute("SELECT COUNT(*) FROM audit_log WHERE action='tool.health_check'").fetchone()[0]
            perms = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
            rev = con.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        finally:
            con.close()
        check("副本库 tool_health_checks 行数与响应一致", rows == payload.get("total"), {"db": rows, "api": payload.get("total")})
        check("audit_log 记录 tool.health_check（每类触发都留痕）", audits >= 3, audits)
        check("permissions 仍为 49（本批次不加权限码）", perms == 49, perms)
        check("副本库版本号为 0029", rev == HEAD, rev)

        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/openapi.json", timeout=30) as resp:
            spec = json.loads(resp.read())
        ops = spec.get("paths", {}).get("/api/v1/tools/health-checks", {})
        check("OpenAPI 暴露 /tools/health-checks 的 GET + POST", sorted(m.upper() for m in ops) == ["GET", "POST"], sorted(ops))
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
