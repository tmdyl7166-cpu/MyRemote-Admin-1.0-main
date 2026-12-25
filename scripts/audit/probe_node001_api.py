"""TASK-NODE-001 真实 HTTP 探针（真实库副本 + 迁移到 0030 + 真实 uvicorn + 真实 JWT + 真实心跳令牌）

验证内容（全部通过真实 HTTP 与真实 SQLite 行核对，不使用 mock）：

1. 副本库从真实库副本升级到 0030；
2. 未登录读节点 = 401；红方成员读列表 = 200（node.read）；红方创建节点 = 403（缺 node.manage）；
3. 超管注册平台级节点 = 201，明文令牌只在此响应出现；库里只存 sha256；
4. 心跳：无令牌 401、错令牌 401、正确令牌 200 且可接槽位来自真实占用；
5. 列表里状态为 online、最后心跳非空、占用数来自节点自报；
6. 把最后心跳手工推到 300 秒前 → 计算状态 heartbeat_timeout，而库里 status 列仍是 online（读不改库）；
7. 不能人工把节点设为在线（422）；
8. 停用后心跳 403（不被心跳复活）；解除停用后心跳 200；
9. 轮换令牌：旧令牌 401、新令牌 200；
10. 项目绑定节点：项目 A 红方可见，非成员按 404（列表不含）；
11. 节点历史含 registered / heartbeat / status_changed / token_rotated，且不含任何明文令牌；
12. audit_log 记录 register / status / rotate_token；
13. 权限码 51 个，node.manage 只授给 superadmin 角色；
14. OpenAPI 暴露 6 个执行节点端点。

用法（仓库根目录）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_node001_api.py
"""

from __future__ import annotations

import hashlib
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
PORT = 8015
BASE = f"http://127.0.0.1:{PORT}/api/v1"
HEAD = "0030_execution_nodes"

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


def request(
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
    headers: dict | None = None,
):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read()
            text = raw.decode("utf-8", "ignore")
            return resp.status, (json.loads(raw) if raw else None), text
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        text = raw.decode("utf-8", "ignore")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = text
        return exc.code, payload, text


def main() -> int:
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="node001-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(workdir / "evidence")
    os.environ.setdefault("SECRET_KEY", "node001-probe-secret-" + "z" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0030", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402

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

        red_id = ensure_user("node001-probe-red")
        outsider_id = ensure_user("node001-probe-outsider")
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

    tokens = {
        "super": create_access_token(subject=super_row["id"]),
        "red": create_access_token(subject=red_id),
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

        status, _, _ = request("GET", "/execution-nodes")
        check("未登录读节点列表 = 401", status == 401, status)

        status, listed, _ = request("GET", "/execution-nodes", tokens["red"])
        check("红方成员读节点列表 = 200（node.read）", status == 200, status)
        check("空表时 total=0 且 summary 不补默认值", (listed or {}).get("total") == 0, (listed or {}).get("total"))

        status, _, _ = request("POST", "/execution-nodes", tokens["red"], {"name": "红方自建", "node_type": "local"})
        check("红方创建节点 = 403（缺 node.manage）", status == 403, status)

        status, created, raw = request(
            "POST",
            "/execution-nodes",
            tokens["super"],
            {
                "name": "探针平台节点",
                "node_type": "local",
                "host": "127.0.0.1",
                "os_name": "Windows",
                "arch": "AMD64",
                "max_concurrency": 4,
                "capability_tags": ["local"],
                "declared_tools": ["python"],
            },
        )
        node_ref = (created or {}).get("node_ref")
        plaintext = (created or {}).get("token") or ""
        check("超管注册平台节点 = 201", status == 201 and bool(node_ref), status)
        check("注册响应带一次性明文令牌与提示", plaintext.startswith("nodetok_") and bool((created or {}).get("token_notice")), plaintext[:12] + "…")
        check("响应体不含 token_hash 字段", "token_hash" not in raw, [k for k in (created or {}) if "token" in k])
        check(
            "响应里 token_hint 只是尾号（…+末 6 位，不含完整明文）",
            (created or {}).get("token_hint") == "…" + plaintext[-6:],
            (created or {}).get("token_hint"),
        )

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute("SELECT * FROM execution_nodes WHERE node_ref=?", (node_ref,)).fetchone()
            stored_hash = row["token_hash"]
            stored_plain_hit = con.execute(
                "SELECT COUNT(*) FROM execution_nodes WHERE token_hash LIKE ?", (plaintext + "%",)
            ).fetchone()[0]
        finally:
            con.close()
        check("库里 token_hash = sha256(明文)", stored_hash == hashlib.sha256(plaintext.encode()).hexdigest(), stored_hash[:12] + "…")
        check("库里没有任何列存明文令牌", stored_plain_hit == 0, stored_plain_hit)

        status, _, _ = request("POST", f"/execution-nodes/{node_ref}/heartbeat", body={"running_tasks": 1})
        check("心跳缺 X-Node-Token = 401", status == 401, status)

        status, wrong, _ = request(
            "POST", f"/execution-nodes/{node_ref}/heartbeat", body={"running_tasks": 1}, headers={"X-Node-Token": "nodetok_wrong"}
        )
        _, wrong_missing, _ = request(
            "POST", "/execution-nodes/NODE-00000000/heartbeat", body={}, headers={"X-Node-Token": "nodetok_wrong"}
        )
        check(
            "错令牌与不存在节点返回同一 401 文案（不泄露节点是否存在）",
            status == 401 and (wrong or {}).get("detail") == (wrong_missing or {}).get("detail"),
            {"status": status, "detail": (wrong or {}).get("detail")},
        )

        status, beat, _ = request(
            "POST",
            f"/execution-nodes/{node_ref}/heartbeat",
            body={"running_tasks": 3, "agent_version": "0.1.0-probe", "capability_tags": ["local", "python"]},
            headers={"X-Node-Token": plaintext},
        )
        check("真实令牌心跳 = 200", status == 200, status)
        check(
            "心跳返回可接槽位 = 上限 4 - 占用 3 = 1",
            (beat or {}).get("available_slots") == 1 and (beat or {}).get("running_tasks") == 3,
            {"available": (beat or {}).get("available_slots"), "running": (beat or {}).get("running_tasks")},
        )
        check("心跳返回下一次间隔 = 阈值/3", (beat or {}).get("next_heartbeat_seconds") == 40, (beat or {}).get("next_heartbeat_seconds"))

        status, listed, _ = request("GET", "/execution-nodes", tokens["super"])
        item = ((listed or {}).get("items") or [{}])[0]
        check(
            "列表状态为 online 且最后心跳非空（来自真实心跳）",
            status == 200 and item.get("status") == "online" and bool(item.get("last_heartbeat_at")),
            {"status": item.get("status"), "last": item.get("last_heartbeat_at")},
        )
        check("列表回报节点自报的版本与占用", item.get("agent_version") == "0.1.0-probe" and item.get("running_tasks") == 3, item.get("agent_version"))
        check("汇总按真实状态统计（online=1，可接 1）", (listed or {}).get("summary", {}).get("by_status", {}).get("online") == 1 and (listed or {}).get("summary", {}).get("available_slots") == 1, (listed or {}).get("summary"))

        con = sqlite3.connect(db_copy)
        try:
            con.execute("UPDATE execution_nodes SET last_heartbeat_at = datetime('now', '-300 seconds') WHERE node_ref=?", (node_ref,))
            con.commit()
        finally:
            con.close()

        status, detail, _ = request("GET", f"/execution-nodes/{node_ref}", tokens["super"])
        check(
            "心跳超 120 秒后计算状态 = heartbeat_timeout 且 stale=true",
            status == 200 and (detail or {}).get("status") == "heartbeat_timeout" and (detail or {}).get("stale") is True,
            (detail or {}).get("status"),
        )
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            still = con.execute("SELECT status FROM execution_nodes WHERE node_ref=?", (node_ref,)).fetchone()["status"]
        finally:
            con.close()
        check("读接口不写库（库里 status 仍为 online）", still == "online", still)

        status, filtered, _ = request("GET", "/execution-nodes?status=heartbeat_timeout", tokens["super"])
        check("状态筛选按计算状态生效（heartbeat_timeout 命中 1 条）", status == 200 and (filtered or {}).get("total") == 1, (filtered or {}).get("total"))

        status, _, _ = request("POST", f"/execution-nodes/{node_ref}/status", tokens["super"], {"status": "online"})
        check("不能人工把节点设为在线 = 422", status == 422, status)

        status, _, _ = request("POST", f"/execution-nodes/{node_ref}/status", tokens["super"], {"status": "disabled", "note": "探针停用"})
        check("超管停用节点 = 200", status == 200, status)
        status, disabled_beat, _ = request(
            "POST", f"/execution-nodes/{node_ref}/heartbeat", body={"running_tasks": 0}, headers={"X-Node-Token": plaintext}
        )
        check("停用后心跳 = 403（不能被心跳复活）", status == 403, status)

        status, reenabled, _ = request("POST", f"/execution-nodes/{node_ref}/status", tokens["super"], {"status": "offline", "note": "探针解除"})
        check("解除停用 = 200 且配置状态回到 offline", status == 200 and (reenabled or {}).get("configured_status") == "offline", (reenabled or {}).get("configured_status"))
        status, beat_again, _ = request(
            "POST", f"/execution-nodes/{node_ref}/heartbeat", body={"running_tasks": 0}, headers={"X-Node-Token": plaintext}
        )
        check("解除停用后心跳恢复 200", status == 200, status)

        status, rotated, rot_raw = request("POST", f"/execution-nodes/{node_ref}/rotate-token", tokens["super"])
        new_plain = (rotated or {}).get("token") or ""
        check("轮换令牌 = 200 且返回新明文", status == 200 and new_plain.startswith("nodetok_") and new_plain != plaintext, new_plain[:12] + "…")
        status, _, _ = request("POST", f"/execution-nodes/{node_ref}/heartbeat", body={}, headers={"X-Node-Token": plaintext})
        check("轮换后旧令牌 = 401", status == 401, status)
        status, _, _ = request("POST", f"/execution-nodes/{node_ref}/heartbeat", body={}, headers={"X-Node-Token": new_plain})
        check("轮换后新令牌 = 200", status == 200, status)

        status, scoped, _ = request(
            "POST",
            "/execution-nodes",
            tokens["super"],
            {"name": "探针项目节点", "node_type": "isolated_lab", "project_id": project["id"], "max_concurrency": 2},
        )
        scoped_ref = (scoped or {}).get("node_ref")
        check("注册项目绑定节点 = 201 且归属项目", status == 201 and (scoped or {}).get("project_id") == project["id"], (scoped or {}).get("project_id"))

        status, red_list, _ = request("GET", "/execution-nodes", tokens["red"])
        red_refs = [i.get("node_ref") for i in (red_list or {}).get("items") or []]
        check(
            "项目 A 红方可见平台节点 + 本项目节点",
            status == 200 and node_ref in red_refs and scoped_ref in red_refs,
            {"refs": red_refs},
        )

        status, _, _ = request("GET", f"/execution-nodes/{scoped_ref}", tokens["outsider"])
        check("无任何项目角色读项目节点 = 404（不泄露存在性）", status == 404, status)
        status, out_list, _ = request("GET", "/execution-nodes", tokens["outsider"])
        check(
            "无任何项目角色读列表 = 403（node.read 来自项目角色，不靠登录即有）",
            status == 403,
            {"status": status, "body": out_list},
        )

        status, events, ev_raw = request("GET", f"/execution-nodes/{node_ref}/events", tokens["super"])
        kinds = {e.get("event_type") for e in events or []}
        check(
            "节点历史包含 registered / heartbeat / status_changed / token_rotated",
            status == 200 and {"registered", "heartbeat", "status_changed", "token_rotated"} <= kinds,
            sorted(kinds),
        )
        check(
            "历史里不含任何明文令牌（含新轮换令牌）",
            plaintext not in ev_raw and (not new_plain or new_plain not in ev_raw),
            "leak" if plaintext in ev_raw else "clean",
        )

        status, events_red, _ = request("GET", f"/execution-nodes/{scoped_ref}/events", tokens["red"])
        check("项目成员可读本项目节点历史", status == 200 and len(events_red or []) >= 1, status)

        # --- 跨项目隔离：在副本库里造项目 B + B 方成员（只写副本库，不碰真实库） ---
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(test_campaigns)")]
            src = con.execute("SELECT * FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
            values = [src[c] for c in cols]
            project_b_id = str(uuid.uuid4())
            values[cols.index("id")] = project_b_id
            values[cols.index("campaign_id")] = "ACC-PROBE-B"
            if "name" in cols:
                values[cols.index("name")] = "探针项目 B"
            con.execute(
                f"INSERT INTO test_campaigns ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                values,
            )
            role_blue = con.execute("SELECT id FROM roles WHERE code='blueteam'").fetchone()["id"]
            blue_b_id = ensure_user("node001-probe-blue-b")
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, created_at, updated_at)"
                " VALUES (?,?,?,?,1,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), project_b_id, blue_b_id, role_blue),
            )
            con.commit()
        finally:
            con.close()
        token_b = create_access_token(subject=blue_b_id)

        status, _, _ = request("GET", f"/execution-nodes/{scoped_ref}", token_b)
        check("项目 B 成员读项目 A 节点详情 = 404（对象级隔离）", status == 404, status)
        status, b_list, _ = request("GET", "/execution-nodes", token_b)
        b_refs = [i.get("node_ref") for i in (b_list or {}).get("items") or []]
        check(
            "项目 B 列表不含项目 A 节点，但可见平台级节点",
            status == 200 and scoped_ref not in b_refs and node_ref in b_refs,
            {"status": status, "refs": b_refs},
        )
        status, _, _ = request("GET", f"/execution-nodes/{scoped_ref}/events", token_b)
        check("项目 B 成员读项目 A 节点历史 = 404", status == 404, status)

        _, super_list, _ = request("GET", "/execution-nodes", tokens["super"])
        super_total = (super_list or {}).get("total")

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            db_total = con.execute("SELECT COUNT(*) FROM execution_nodes").fetchone()[0]
            audits = {
                r["action"]: r["c"]
                for r in con.execute(
                    "SELECT action, COUNT(*) AS c FROM audit_log WHERE action LIKE 'execution_node.%' GROUP BY action"
                ).fetchall()
            }
            perms = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
            manage_roles = [
                r["code"]
                for r in con.execute(
                    "SELECT ro.code FROM role_permissions rp"
                    " JOIN permissions p ON p.id = rp.permission_id"
                    " JOIN roles ro ON ro.id = rp.role_id"
                    " WHERE p.codename = 'node.manage'"
                ).fetchall()
            ]
            rev = con.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        finally:
            con.close()
        check("副本库节点行数与超管列表 total 一致", db_total == super_total == 2, {"db": db_total, "api": super_total})
        check("audit_log 记录 register / status / rotate_token", {"execution_node.register", "execution_node.status", "execution_node.rotate_token"} <= set(audits), audits)
        check("permissions = 51（0030 新增 node.read / node.manage）", perms == 51, perms)
        check("node.manage 只授给 superadmin 角色", manage_roles == ["superadmin"], manage_roles)
        check("副本库版本号为 0030", rev == HEAD, rev)

        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/openapi.json", timeout=30) as resp:
            spec = json.loads(resp.read())
        paths = spec.get("paths", {})
        node_paths = {p: sorted(m.upper() for m in ops) for p, ops in paths.items() if p.startswith("/api/v1/execution-nodes")}
        expected = {
            "/api/v1/execution-nodes": ["GET", "POST"],
            "/api/v1/execution-nodes/{node_ref}": ["GET"],
            "/api/v1/execution-nodes/{node_ref}/events": ["GET"],
            "/api/v1/execution-nodes/{node_ref}/heartbeat": ["POST"],
            "/api/v1/execution-nodes/{node_ref}/status": ["POST"],
            "/api/v1/execution-nodes/{node_ref}/rotate-token": ["POST"],
        }
        check("OpenAPI 暴露 6 个执行节点端点（方法齐全）", node_paths == expected, node_paths)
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
