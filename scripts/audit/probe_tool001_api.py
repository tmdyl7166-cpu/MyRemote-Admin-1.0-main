"""TASK-TOOL-001 真实 HTTP 探针（副本库 + 真实 uvicorn + 真实 JWT）

验证内容：
1. /api/v1/tools/lifecycle 需要登录（401），登录后返回全部已登记工具的六阶段生命周期；
2. 本机未安装 nmap/syft/grype → 阶段 2 真实为 NOT_INSTALLED，阶段 3 为 ADAPTER_READY（适配器已注册），
   不带环境/目标上下文时阶段 4/5 为 NOT_EVALUATED，ready_for_execution=False（不谎称可执行）；
3. 内置 web_security_runner：阶段 2 INSTALLED、阶段 3 ADAPTER_READY；
4. 带 environment_id/target_id 时阶段 4/5 被真实评估（不再是 NOT_EVALUATED）；
5. 项目隔离：项目 A 成员拿项目 B 的环境 / 目标查生命周期 → 404；无成员关系用户查 A → 404；
   观察方成员（有 project.read）可查 A → 200；未知 tool_key → 404；
6. 不存在任何"每工具执行 API"（OpenAPI 中没有 /tools/**/invoke|execute|run 之类路径）。

用法（仓库根目录）：
    python scripts/audit/probe_tool001_api.py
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
PORT = 8012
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


def stage_map(item: dict) -> dict:
    return {s["stage"]: s for s in item.get("stages", [])}


def main() -> int:
    if not SOURCE_DB.exists():
        print(f"缺少真实库副本源：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="tool001-probe-"))
    db_copy = workdir / "test_database.tool001probe.db"
    evidence_dir = workdir / "evidence"
    shutil.copy2(SOURCE_DB, db_copy)

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    try:
        project_a = con.execute("SELECT id, campaign_id FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        if project_a is None or super_row is None:
            print("副本库缺少项目或超级管理员")
            return 2
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam'").fetchone()
        role_obs = con.execute("SELECT id FROM roles WHERE code='observer'").fetchone()
        if role_red is None or role_obs is None:
            print("缺少 redteam / observer 角色种子")
            return 2
        env_a = con.execute(
            "SELECT id, environment_id FROM test_environments WHERE project_id=? ORDER BY created_at LIMIT 1",
            (project_a["id"],),
        ).fetchone()
        target_a = (
            con.execute(
                "SELECT target_id FROM environment_targets WHERE environment_id=? AND enabled=1 ORDER BY created_at LIMIT 1",
                (env_a["id"],),
            ).fetchone()
            if env_a is not None
            else None
        )
        if env_a is None or target_a is None:
            print("项目 A 缺少可用的环境/目标")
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

        member_id = ensure_user("tool001-probe-member")
        observer_id = ensure_user("tool001-probe-observer")
        outsider_id = ensure_user("tool001-probe-outsider")
        for uid, rid in ((member_id, role_red["id"]), (observer_id, role_obs["id"])):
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

        # 项目 B + 环境 B + 目标 B（只在副本库自建）
        pid_b = str(uuid.uuid4())
        code_b = f"PRJ-TOOL001-B-{uuid.uuid4().hex[:6].upper()}"
        con.execute(
            "INSERT INTO test_campaigns (id, campaign_id, name, description, scope, status, created_by, created_at)"
            " VALUES (?,?,?,?,?,'planned',?,datetime('now'))",
            (pid_b, code_b, "TOOL-001 隔离探针项目 B", "副本库自建，仅用于跨项目隔离验证", "{}", super_row["id"]),
        )
        env_b_id = str(uuid.uuid4())
        con.execute(
            "INSERT INTO test_environments (id, environment_id, name, env_type, isolation_level, project_id, status, config, created_by, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,datetime('now'),datetime('now'))",
            (env_b_id, f"ENV-T1B-{uuid.uuid4().hex[:6].upper()}", "TOOL-001 探针环境 B", "local", "isolated", pid_b, "pending_check", "{}", super_row["id"]),
        )
        target_b = f"TGT-T1B-{uuid.uuid4().hex[:6].upper()}"
        con.execute(
            "INSERT INTO environment_targets (id, target_id, environment_id, name, target_type, address, port, protocol, enabled, created_by, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,1,?,datetime('now'))",
            (str(uuid.uuid4()), target_b, env_b_id, "探针目标 B", "web_service", "127.0.0.1", 8020, "http", super_row["id"]),
        )
        con.commit()
        project_a_id = project_a["id"]
        env_a_id = env_a["id"]
        env_a_code = env_a["environment_id"]
        target_a_code = target_a["target_id"]
    finally:
        con.close()

    print(f"副本库：{db_copy}")
    print(f"项目 A：{project_a_id} / 环境 A：{env_a_code} / 目标 A：{target_a_code}；项目 B：{pid_b} / 环境 B：{env_b_id} / 目标 B：{target_b}")

    os.environ["DATABASE_URL"] = f"sqlite:///{db_copy.as_posix()}"
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "tool001-probe-secret-" + "z" * 40)
    sys.path.insert(0, str(REPO))
    from backend.core.security import create_access_token  # noqa: E402

    tokens = {
        "super": create_access_token(subject=super_row["id"]),
        "member": create_access_token(subject=member_id),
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

        # 1) 未登录 → 401
        status, _ = request("GET", "/tools/lifecycle")
        check("未登录读 /tools/lifecycle = 401", status == 401, status)

        # 2) 列表
        status, listing = request("GET", "/tools/lifecycle", tokens["member"])
        items = {it["tool_key"]: it for it in ((listing or {}).get("items") or [])}
        check("成员读 /tools/lifecycle = 200", status == 200, {"status": status, "total": (listing or {}).get("total")})
        check(
            "列表包含全部已登记工具且每个都有 6 个阶段",
            bool(items) and all(len(it.get("stages") or []) == 6 for it in items.values()),
            {"tools": len(items), "counts": (listing or {}).get("counts")},
        )
        check("列表含 nmap / syft / grype / web_security_runner", all(k in items for k in ("nmap", "syft", "grype", "web_security_runner")), sorted(items))

        # 3) 本机未安装的外部工具：不谎称可执行
        for key in ("nmap", "syft", "grype"):
            st = stage_map(items.get(key, {}))
            check(
                f"{key}：阶段 2 真实探测为 NOT_INSTALLED（本机 PATH 无该二进制）",
                st.get("installation", {}).get("status") == "NOT_INSTALLED",
                st.get("installation", {}).get("detail"),
            )
            check(
                f"{key}：阶段 3 ADAPTER_READY（适配器已注册）",
                st.get("adaptation", {}).get("status") == "ADAPTER_READY",
                st.get("adaptation", {}).get("detail"),
            )
            check(
                f"{key}：无上下文时阶段 4/5 未评估且不可进入执行链",
                st.get("compatibility", {}).get("status") == "NOT_EVALUATED"
                and st.get("authorization", {}).get("status") == "NOT_EVALUATED"
                and items.get(key, {}).get("ready_for_execution") is False,
                items.get(key, {}).get("blocked_at"),
            )

        # 4) 内置 Runner
        ws = stage_map(items.get("web_security_runner", {}))
        check(
            "web_security_runner：内置 Runner 阶段 2 INSTALLED / 阶段 3 ADAPTER_READY",
            items.get("web_security_runner", {}).get("source") == "builtin"
            and ws.get("installation", {}).get("status") == "INSTALLED"
            and ws.get("adaptation", {}).get("status") == "ADAPTER_READY",
            ws.get("adaptation", {}).get("detail"),
        )

        # 5) 带上下文评估阶段 4/5
        status, ctx = request(
            "GET",
            f"/tools/lifecycle/nmap?environment_id={env_a_code}&target_id={target_a_code}",
            tokens["member"],
        )
        st = stage_map(ctx or {})
        check("成员带环境/目标查 nmap 生命周期 = 200", status == 200, status)
        check(
            "阶段 4 被真实评估（COMPATIBLE / INCOMPATIBLE）",
            st.get("compatibility", {}).get("status") in {"COMPATIBLE", "INCOMPATIBLE"},
            {"status": st.get("compatibility", {}).get("status"), "detail": st.get("compatibility", {}).get("detail")},
        )
        check(
            "阶段 5 被真实评估（AUTHORIZED / BLOCKED）",
            st.get("authorization", {}).get("status") in {"AUTHORIZED", "BLOCKED"},
            {"status": st.get("authorization", {}).get("status"), "detail": st.get("authorization", {}).get("detail")},
        )
        check(
            "响应回显上下文（环境返回业务编号，不回内部 id）",
            (ctx or {}).get("context") == {"environment_id": env_a_code, "target_id": target_a_code},
            (ctx or {}).get("context"),
        )

        status, ctx2 = request("GET", f"/tools/lifecycle/nmap?environment_id={env_a_id}", tokens["observer"])
        check("观察方成员（project.read）可查环境生命周期 = 200", status == 200, status)

        # 6) 项目隔离
        status, _ = request("GET", f"/tools/lifecycle/nmap?environment_id={env_b_id}", tokens["member"])
        check("项目 A 成员用项目 B 的环境查生命周期 = 404", status == 404, status)
        status, _ = request("GET", f"/tools/lifecycle/nmap?target_id={target_b}", tokens["member"])
        check("项目 A 成员用项目 B 的目标查生命周期 = 404", status == 404, status)
        status, _ = request("GET", f"/tools/lifecycle/nmap?environment_id={env_b_id}", tokens["observer"])
        check("项目 A 观察方用项目 B 的环境查生命周期 = 404", status == 404, status)
        status, _ = request("GET", f"/tools/lifecycle/nmap?environment_id={env_a_code}", tokens["outsider"])
        check("无成员关系用户查项目 A 环境生命周期 = 404", status == 404, status)
        status, _ = request("GET", f"/tools/lifecycle/nmap?environment_id={env_a_id}", tokens["super"])
        check("超级管理员查环境生命周期 = 200", status == 200, status)

        # 7) 未知工具
        status, _ = request("GET", "/tools/lifecycle/not-a-real-tool", tokens["member"])
        check("未知 tool_key = 404", status == 404, status)

        # 8) 不存在每工具执行 API
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/openapi.json", timeout=30) as resp:
            spec = json.loads(resp.read())
        tool_paths = sorted(p for p in spec.get("paths", {}) if "/tools" in p)
        # 每工具执行 API 的形态：路径段里出现 invoke / execute / launch，或独立段 /run（不含 /runners 这类注册表）
        per_tool_exec = [
            p
            for p in tool_paths
            if any(seg in ("invoke", "execute", "launch", "run") for seg in p.lower().strip("/").split("/"))
        ]
        check("OpenAPI 中没有每工具执行 API", per_tool_exec == [], {"tools_paths": tool_paths, "per_tool_exec": per_tool_exec})
        methods = sorted(m.upper() for p in tool_paths if "lifecycle" in p for m in spec["paths"][p])
        check("生命周期端点只有 GET（只读）", set(methods) == {"GET"}, methods)

        # 9) 副本库行数（确认没有写坏数据）
        con = sqlite3.connect(db_copy)
        try:
            tools_total = con.execute("SELECT COUNT(*) FROM attack_tools").fetchone()[0]
            seeds = con.execute("SELECT tool_key, status FROM attack_tools WHERE tool_key IN ('syft','grype') ORDER BY tool_key").fetchall()
        finally:
            con.close()
        check("副本库 attack_tools = 34 且 syft/grype 已登记", tools_total == 34 and [s[0] for s in seeds] == ["grype", "syft"], {"tools_total": tools_total, "seeds": seeds})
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