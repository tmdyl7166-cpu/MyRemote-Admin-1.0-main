"""TASK-TOOL-001（0033 状态机与真实执行）真实 HTTP 探针

与 0027 那批的 `probe_tool001_api.py`（工具生命周期只读视图）不同：本探针对应迁移 0033
的 15 态状态机 + 统一执行引擎，全部检查都落在**真实 HTTP 响应 / 真实进程输出 / 真实磁盘
产物 / 真实数据库行**上，任何一条对不上就 FAIL，不用 mock。

覆盖：
 1. 副本库迁移到 0033：16 个新列、2 张新表、4 个内置工具种子 INSTALLED、权限基线 51/105 不变；
 2. 状态机：15 态定义、未登录 401、非法动作 409 + rejected 账本、系统动作不接受人工提交；
 3. 真实闸门：非 READY 工具直接发起执行 → 409，不会偷偷跑；
 4. 真实执行：http_probe 对**本机真实 HTTP 服务**发起请求 → SUCCEEDED，状态码/正文哈希可核对；
 5. 证据闭环：产物真实落盘，磁盘 SHA-256 与接口 integrity 一致；
 6. 其它内置工具：dns_probe（真实解析 localhost）、host_audit（真实读取本机基线）；
 7. 未安装 CLI 工具（nmap）不会被伪造成 SUCCEEDED；
 8. 禁用后无法执行；解除禁用 + 真实健康检查可回到 READY；
 9. 跨项目隔离 404 / 无 tool.read 403；
10. OpenAPI 暴露 6 条新端点。

用法（仓库根目录）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_tool001_state_api.py
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE_DB = REPO / "test_database.db"
API_PORT = 8018
TARGET_PORT = 8019
BASE = f"http://127.0.0.1:{API_PORT}/api/v1"
HEAD = "0033_tool_state_machine_runs"
BODY = b"tool001-probe-real-http-body"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> bool:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))
    return bool(ok)


def wait_port(port: int, timeout: float = 120.0) -> bool:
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
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None), raw.decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        text = raw.decode("utf-8", "ignore")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = text
        return exc.code, payload, text


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - 标准库回调
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *args):  # noqa: D401 - 静音
        return


def start_target_server() -> http.server.ThreadingHTTPServer:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", TARGET_PORT), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def wait_run(token: str, run_ref: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    payload: dict = {}
    while time.time() < deadline:
        status, payload, _ = request("GET", f"/tools/runs/{run_ref}", token)
        if status == 200 and (payload or {}).get("status") in ("SUCCEEDED", "FAILED", "BLOCKED"):
            return payload
        time.sleep(0.5)
    return payload


def health_check(token: str, tool_key: str) -> int:
    status, _, _ = request("POST", "/tools/health-checks", token, {"tool_key": tool_key, "check_type": "manual"})
    return status


def main() -> int:  # noqa: C901 - 线性探针，长函数是有意的
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="tool001-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    evidence_dir = workdir / "evidence"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "tool001-probe-secret-" + "t" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0033", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402

    new_cols = {
        "lifecycle_state", "state_changed_at", "state_changed_by", "enabled", "installed_version",
        "install_method", "platforms", "dependencies", "input_schema", "output_schema",
        "timeout_seconds", "resource_budget", "required_capabilities", "health_check_method",
        "artifact_hash", "last_error",
    }
    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    env_id = target_ref = None
    super_id = red_id = observer_id = None
    other_membership_ready = False
    try:
        cols = {row[1] for row in con.execute("PRAGMA table_info(attack_tools)")}
        check("attack_tools 16 个新列齐全", new_cols <= cols, sorted(new_cols - cols))
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check(
            "新表 tool_state_events / tool_execution_runs 存在",
            {"tool_state_events", "tool_execution_runs"} <= tables,
            sorted({"tool_state_events", "tool_execution_runs"} & tables),
        )
        seeds = {
            row["tool_key"]: row["lifecycle_state"]
            for row in con.execute(
                "SELECT tool_key, lifecycle_state FROM attack_tools"
                " WHERE tool_key IN ('http_probe','dns_probe','tls_probe','host_audit')"
            )
        }
        check("4 个内置工具种子为 INSTALLED", len(seeds) == 4 and set(seeds.values()) == {"INSTALLED"}, seeds)
        codes = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
        rp = con.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
        check("权限基线不变（51 / 105）", (codes, rp) == (51, 105), {"permissions": codes, "role_permissions": rp})

        env_row = con.execute(
            "SELECT id, environment_id, network_cidr FROM test_environments ORDER BY created_at LIMIT 1"
        ).fetchone()
        if env_row is None:
            print("副本库没有测试环境")
            return 2
        env_id = env_row["environment_id"]
        evidence = {
            "passed": True,
            "execution_node": "local-restricted",
            "loopback_only_scope": True,
            "probe": "tool001-state",
            "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        }
        con.execute(
            "UPDATE test_environments SET status='active', isolation_verified=1, last_check_status='passed',"
            " isolation_evidence=?, authorization_status='authorized' WHERE id=?",
            (json.dumps(evidence), env_row["id"]),
        )
        target_row = con.execute(
            "SELECT id, target_id FROM environment_targets WHERE environment_id=? AND enabled=1"
            " ORDER BY created_at LIMIT 1",
            (env_row["id"],),
        ).fetchone()
        if target_row is None:
            target_row = con.execute(
                "SELECT id, target_id FROM environment_targets WHERE environment_id=? ORDER BY created_at LIMIT 1",
                (env_row["id"],),
            ).fetchone()
        if target_row is None:
            print("副本库没有目标")
            return 2
        target_ref = target_row["target_id"]
        con.execute(
            "UPDATE environment_targets SET address='127.0.0.1', port=?, protocol='http', enabled=1,"
            " verified_ips='[\"127.0.0.1\"]', verified_at=datetime('now') WHERE id=?",
            (TARGET_PORT, target_row["id"]),
        )

        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        super_id = super_row["id"]
        red_row = con.execute("SELECT id FROM users WHERE username='yeling-user'").fetchone()
        if red_row is None:
            red_row = con.execute("SELECT id FROM users WHERE is_superuser=0 ORDER BY date_joined LIMIT 1").fetchone()
        red_id = red_row["id"]
        obs_row = con.execute("SELECT id FROM users WHERE username='dev-observer'").fetchone()
        observer_id = obs_row["id"] if obs_row else None

        # 造一个"另一个项目 + 红方成员"，用来验证真实跨项目 404（只在副本库，不动真实库）
        role_row = con.execute("SELECT id FROM roles WHERE code='redteam' AND scope='PROJECT'").fetchone()
        if role_row is not None:
            other_campaign = f"CMP-T001-{uuid.uuid4().hex[:6].upper()}"
            other_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO test_campaigns (id, campaign_id, name, status, created_by, created_at)"
                " VALUES (?,?,?,?,?,datetime('now'))",
                (other_id, other_campaign, "TOOL-001 探针另一个项目", "planned", super_id),
            )
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, assigned_by, created_at, updated_at)"
                " VALUES (?,?,?,?,1,?,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), other_id, red_id, role_row["id"], super_id),
            )
            other_membership_ready = True
        con.commit()
    finally:
        con.close()

    tokens = {"super": create_access_token(subject=super_id), "red": create_access_token(subject=red_id)}
    if observer_id:
        tokens["observer"] = create_access_token(subject=observer_id)

    target_server = start_target_server()
    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    env["LOCAL_WORKER_ENABLED"] = "false"
    env["ENVIRONMENT"] = "production"
    server = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "backend.main:app",
            "--host", "127.0.0.1", "--port", str(API_PORT), "--log-level", "warning",
        ],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_port(API_PORT, 120):
            print("uvicorn 启动失败，日志尾部：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2
        time.sleep(2)

        # --- 状态机定义与权限 ---
        check("state-machine 未登录 401", request("GET", "/tools/state-machine")[0] == 401)
        status, machine, _ = request("GET", "/tools/state-machine", tokens["super"])
        states = [s.get("state") if isinstance(s, dict) else s for s in (machine or {}).get("states", [])]
        check(
            "state-machine 返回 15 个状态且只有 READY 可执行",
            status == 200 and len(states) == 15 and (machine or {}).get("executable_states") == ["READY"],
            {"status": status, "states": len(states)},
        )
        status, state_body, _ = request("GET", "/tools/http_probe/state", tokens["super"])
        check(
            "http_probe 初始 INSTALLED 且有合法动作",
            status == 200
            and (state_body or {}).get("lifecycle_state") == "INSTALLED"
            and bool((state_body or {}).get("allowed_actions")),
            {"status": status, "state": (state_body or {}).get("lifecycle_state")},
        )

        # --- 闸门：非 READY 不许执行 ---
        status, not_ready, _ = request(
            "POST", "/tools/http_probe/runs", tokens["super"],
            {"environment_id": env_id, "target_id": target_ref, "params": {}},
        )
        check(
            "非 READY 直接执行 = 409（真闸门）",
            status == 409,
            {"status": status, "detail": (not_ready or {}).get("detail")},
        )

        # --- 非法动作 / 系统动作 ---
        status, illegal, _ = request(
            "POST", "/tools/http_probe/state", tokens["super"],
            {"action": "provide_config", "reason": "探针：非法跳转"},
        )
        check(
            "非法动作 = 409 且写明不允许",
            status == 409 and "不允许" in ((illegal or {}).get("detail") or ""),
            (illegal or {}).get("detail"),
        )
        status, system_only, _ = request(
            "POST", "/tools/http_probe/state", tokens["super"],
            {"action": "install_ok", "reason": "探针：手工宣布安装"},
        )
        check(
            "系统动作人工提交 = 409 且写明系统触发",
            status == 409 and "系统触发" in ((system_only or {}).get("detail") or ""),
            (system_only or {}).get("detail"),
        )

        # --- 真实健康检查驱动状态机 ---
        check("真实健康检查 200", health_check(tokens["super"], "http_probe") == 200)
        status, state_body, _ = request("GET", "/tools/http_probe/state", tokens["super"])
        check(
            "健康检查把 http_probe 推进到 READY",
            status == 200
            and (state_body or {}).get("lifecycle_state") == "READY"
            and (state_body or {}).get("executable") is True,
            {"state": (state_body or {}).get("lifecycle_state"), "executable": (state_body or {}).get("executable")},
        )
        trail = [(e.get("action"), e.get("to_state"), e.get("result")) for e in (state_body or {}).get("events", [])]
        check("迁移账本记录 health_ok → READY（ok）", ("health_ok", "READY", "ok") in trail, trail[:4])

        # --- 真实执行 http_probe ---
        status, created, _ = request(
            "POST", "/tools/http_probe/runs", tokens["super"],
            {"environment_id": env_id, "target_id": target_ref, "params": {}},
        )
        run_ref = (created or {}).get("run_ref")
        check(
            "READY 工具发起执行 = 202 + TRUN 编号 + poll 地址",
            status == 202
            and str(run_ref or "").startswith("TRUN-")
            and (created or {}).get("poll") == f"/tools/runs/{run_ref}",
            {"status": status, "run_ref": run_ref},
        )
        detail = wait_run(tokens["super"], run_ref)
        metrics = ((detail or {}).get("result") or {}).get("metrics") or {}
        expected_sha = hashlib.sha256(BODY).hexdigest()
        check(
            "http_probe 真实执行 SUCCEEDED",
            (detail or {}).get("status") == "SUCCEEDED",
            {"status": (detail or {}).get("status"), "error": (detail or {}).get("error")},
        )
        check(
            "真实状态码 200 且正文大小一致",
            metrics.get("status_code") == 200 and metrics.get("body_bytes") == len(BODY),
            {"code": metrics.get("status_code"), "bytes": metrics.get("body_bytes")},
        )
        check(
            "正文 SHA-256 与真实服务响应一致",
            (metrics.get("body_sha256") or "").lower() == expected_sha,
            {"got": metrics.get("body_sha256"), "expect": expected_sha},
        )
        check(
            "安全头基线被真实识别（缺失项如实记录）",
            isinstance(metrics.get("missing_security_headers"), list)
            and len(metrics.get("missing_security_headers") or []) > 0,
            metrics.get("missing_security_headers"),
        )

        integrity = (detail or {}).get("integrity") or {}
        artifacts = (detail or {}).get("artifacts") or []
        disk_ok = bool(artifacts)
        disk_detail = []
        for art in artifacts:
            path = Path(str(art.get("path") or ""))
            if not path.exists():
                disk_ok = False
                disk_detail.append(f"missing {path}")
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            match = digest == (art.get("sha256") or "").lower()
            disk_ok = disk_ok and match
            disk_detail.append({"file": path.name, "bytes": path.stat().st_size, "sha_match": match})
        check("证据产物真实落盘且磁盘哈希与台账一致", disk_ok, disk_detail)
        check(
            "接口 integrity 复算 failed=0",
            (integrity.get("failed") == 0) and ((integrity.get("total") or integrity.get("checked") or 0) >= 1),
            integrity,
        )

        # --- 数据库行核对 ---
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute(
                "SELECT status, exit_code, duration_ms, artifacts FROM tool_execution_runs WHERE run_ref=?",
                (run_ref,),
            ).fetchone()
            check(
                "DB 里这次 run 落成终态行",
                row is not None
                and row["status"] == "SUCCEEDED"
                and row["duration_ms"] is not None
                and bool(row["artifacts"]),
                dict(row) if row is not None else None,
            )
            rejected = con.execute(
                "SELECT COUNT(*) FROM tool_state_events e"
                " JOIN attack_tools t ON t.id = e.tool_pk"
                " WHERE t.tool_key='http_probe' AND e.result='rejected'"
            ).fetchone()[0]
            check("非法/系统动作都留下 rejected 账本行", rejected >= 2, rejected)
            audits = {r[0] for r in con.execute("SELECT action FROM audit_log WHERE action LIKE 'tool.%'")}
            check("审计记录 tool.run.start", "tool.run.start" in audits, sorted(audits))
        finally:
            con.close()

        # --- dns_probe 真实解析 ---
        check("dns_probe 健康检查 200", health_check(tokens["super"], "dns_probe") == 200)
        status, dns_run, _ = request(
            "POST", "/tools/dns_probe/runs", tokens["super"],
            {"environment_id": env_id, "params": {"name": "localhost", "record_types": ["A"]}},
        )
        dns_detail = wait_run(tokens["super"], (dns_run or {}).get("run_ref")) if status == 202 else {}
        dns_metrics = ((dns_detail or {}).get("result") or {}).get("metrics") or {}
        a_records = json.dumps(dns_metrics.get("records") or dns_metrics, ensure_ascii=False)
        check(
            "dns_probe 真实解析 localhost → SUCCEEDED 且含 127.0.0.1",
            (dns_detail or {}).get("status") == "SUCCEEDED" and "127.0.0.1" in a_records,
            {"status": (dns_detail or {}).get("status"), "has_a": "127.0.0.1" in a_records},
        )

        # --- host_audit 真实读本机 ---
        check("host_audit 健康检查 200", health_check(tokens["super"], "host_audit") == 200)
        status, host_run, _ = request(
            "POST", "/tools/host_audit/runs", tokens["super"], {"environment_id": env_id, "params": {}}
        )
        host_detail = wait_run(tokens["super"], (host_run or {}).get("run_ref")) if status == 202 else {}
        host_metrics = ((host_detail or {}).get("result") or {}).get("metrics") or {}
        check(
            "host_audit 真实读取本机基线（platform=windows）",
            (host_detail or {}).get("status") == "SUCCEEDED"
            and (host_metrics.get("platform") or "").lower().startswith("win"),
            {"status": (host_detail or {}).get("status"), "platform": host_metrics.get("platform")},
        )

        # --- 未安装 CLI 工具不被伪造 ---
        status, nmap_resp, _ = request(
            "POST", "/tools/nmap/runs", tokens["super"],
            {"environment_id": env_id, "target_id": target_ref, "params": {"ports": "1-10"}},
        )
        check("nmap 未安装 → 409（不会伪造成功）", status == 409, {"status": status, "detail": (nmap_resp or {}).get("detail")})

        # --- 禁用 / 恢复 ---
        status, disabled, _ = request(
            "POST", "/tools/http_probe/state", tokens["super"], {"action": "disable", "reason": "探针：禁用"}
        )
        disabled_state = (disabled or {}).get("state") or {}
        check(
            "禁用 http_probe = 200 且进入 DISABLED",
            status == 200 and disabled_state.get("lifecycle_state") == "DISABLED",
            {"status": status, "state": disabled_state.get("lifecycle_state")},
        )
        status, blocked, _ = request(
            "POST", "/tools/http_probe/runs", tokens["super"],
            {"environment_id": env_id, "target_id": target_ref, "params": {}},
        )
        check(
            "禁用后执行 = 409 且原因含禁用",
            status == 409 and "禁用" in ((blocked or {}).get("detail") or ""),
            {"status": status, "detail": (blocked or {}).get("detail")},
        )
        status, enabled, _ = request(
            "POST", "/tools/http_probe/state", tokens["super"], {"action": "enable", "reason": "探针：恢复"}
        )
        enabled_state = (enabled or {}).get("state") or {}
        check(
            "解除禁用回到 REGISTERED",
            status == 200 and enabled_state.get("lifecycle_state") == "REGISTERED",
            enabled_state.get("lifecycle_state"),
        )
        con = sqlite3.connect(db_copy)
        try:
            state_audits = con.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='tool.state' AND target_ref='http_probe'"
            ).fetchone()[0]
        finally:
            con.close()
        check("人工状态迁移写入 tool.state 审计（≥2 条：禁用 + 恢复）", state_audits >= 2, state_audits)
        health_check(tokens["super"], "http_probe")
        status, back, _ = request("GET", "/tools/http_probe/state", tokens["super"])
        check(
            "REGISTERED 经真实健康检查回到 READY（解除禁用不会永久卡死）",
            status == 200 and (back or {}).get("lifecycle_state") == "READY",
            (back or {}).get("lifecycle_state"),
        )

        # --- 跨项目 / 角色隔离 ---
        if other_membership_ready:
            status, _, _ = request("GET", f"/tools/runs/{run_ref}", tokens["red"])
            check("他项目红方成员读本项 run = 404", status == 404, status)
            status, listed, _ = request("GET", "/tools/runs", tokens["red"])
            refs = {item.get("run_ref") for item in (listed or {}).get("items", [])}
            check(
                "其 run 列表不含本项执行",
                status == 200 and run_ref not in refs,
                {"status": status, "count": len(refs)},
            )
        else:
            check("跨项目隔离用例可执行（需要 PROJECT 级 redteam 角色种子）", False, "roles 表缺少 redteam")
        if observer_id:
            status, _, _ = request("GET", f"/tools/runs/{run_ref}", tokens["observer"])
            check("无 tool.read 的观察员读 run = 403", status == 403, status)
        status, runs_list, _ = request("GET", "/tools/runs", tokens["super"])
        check(
            "管理员 run 列表含本次执行",
            status == 200 and run_ref in {item.get("run_ref") for item in (runs_list or {}).get("items", [])},
            {"status": status, "total": (runs_list or {}).get("total")},
        )

        # --- OpenAPI ---
        with urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/openapi.json", timeout=60) as resp:
            spec = json.loads(resp.read())
        paths = spec.get("paths") or {}
        expected_paths = [
            "/api/v1/tools/state-machine",
            "/api/v1/tools/runs",
            "/api/v1/tools/runs/{run_ref}",
            "/api/v1/tools/{tool_key}/state",
            "/api/v1/tools/{tool_key}/runs",
        ]
        check(
            "OpenAPI 暴露状态机与执行端点",
            all(p in paths for p in expected_paths),
            [p for p in expected_paths if p not in paths],
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
        target_server.shutdown()

    passed = sum(1 for item in CHECKS if item["ok"])
    total = len(CHECKS)
    report = {"total": total, "passed": passed, "failed": total - passed, "checks": CHECKS, "workdir": str(workdir)}
    (workdir / "probe_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{passed}/{total} PASS，报告：{workdir / 'probe_report.json'}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
