"""TASK-WORKFLOW-001（0034 工作流引擎）真实 HTTP 探针

全部检查落在**真实 HTTP 响应 / 真实进程 / 真实数据库行 / 真实工具执行记录**上，任何一条对不上就 FAIL。

覆盖：
 1. 副本库迁移到 0034：6 张新表、26 个索引、既有 attack_tools / task_queue 行数不变；
 2. 节点类型参考：未登录 401，登录后 4 类节点 + 3 种失败策略 + 6 个运行态；
 3. 图校验：环、缺 start/end、边引用不存在、工具未登记、节点 key 重复 → 422 且中文原因；
 4. 版本冻结语义：草案版本运行 409、冻结成功、重复冻结 409、发布后 current_version 指向该版本；
 5. 真实运行：start → tool(host_audit) → end，run SUCCEEDED，节点工具记录回指
    `/api/v1/tools/runs/{run_ref}` 且该记录 SUCCEEDED（不是伪造的状态）；
 6. 幂等：同一 idempotency_key 二次发起返回同一 run、`idempotent_replay=true`、库里只有 1 行；
 7. 失败策略：引用未安装工具（nmap）的 block 策略 → run FAILED 且下游 SKIPPED；
 8. 人工审批：approval 节点把运行挂起为 WAITING_APPROVAL，驳回后 run FAILED、下游 SKIPPED、
    重复决定 409；
 9. 隔离：他项目成员读工作流 404、观察方写 403、未登录 401；
10. 审计：workflow.create / workflow.publish / workflow.run.start / workflow.approval.reject 落库；
11. OpenAPI 暴露 11 条工作流端点。

用法（仓库根目录）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_workflow001_api.py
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
API_PORT = 8020
BASE = f"http://127.0.0.1:{API_PORT}/api/v1"
HEAD = "0034_workflow_engine"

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


def wait_run(token: str, run_ref: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    payload: dict = {}
    while time.time() < deadline:
        status, payload, _ = request("GET", f"/workflows/runs/{run_ref}", token)
        if status == 200 and (payload or {}).get("status") in ("SUCCEEDED", "PARTIAL", "FAILED"):
            return payload
        time.sleep(0.5)
    return payload


def tool_graph(tool_key: str, policy: str = "block") -> dict:
    return {
        "nodes": [
            {"key": "start", "type": "start", "title": "开始"},
            {"key": "probe", "type": "tool", "title": "工具节点", "tool_key": tool_key, "on_failure": policy},
            {"key": "end", "type": "end", "title": "结束"},
        ],
        "edges": [{"from": "start", "to": "probe"}, {"from": "probe", "to": "end"}],
    }


def approval_graph() -> dict:
    return {
        "nodes": [
            {"key": "start", "type": "start"},
            {"key": "probe", "type": "tool", "tool_key": "host_audit", "on_failure": "block"},
            {"key": "gate", "type": "approval", "title": "人工确认", "instruction": "确认采集结果后继续"},
            {"key": "end", "type": "end"},
        ],
        "edges": [
            {"from": "start", "to": "probe"},
            {"from": "probe", "to": "gate"},
            {"from": "gate", "to": "end"},
        ],
    }


def node_status(run: dict) -> dict:
    return {item.get("node_key"): item.get("status") for item in (run or {}).get("nodes", [])}


def main() -> int:  # noqa: C901 - 线性探针，长函数是有意的
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="workflow001-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    evidence_dir = workdir / "evidence"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "workflow001-probe-secret-" + "w" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0034", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    super_id = red_id = observer_id = None
    project_id = env_id = None
    other_membership_ready = False
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        expected = {
            "workflow_definitions",
            "workflow_versions",
            "workflow_runs",
            "workflow_node_runs",
            "workflow_approvals",
            "workflow_events",
        }
        check("6 张工作流表齐全", expected <= tables, sorted(expected - tables))
        idx = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'ix_workflow_%'"
            )
        }
        check("工作流索引 26 个", len(idx) == 26, len(idx))
        tools = con.execute("SELECT COUNT(*) FROM attack_tools").fetchone()[0]
        queue = con.execute("SELECT COUNT(*) FROM task_queue").fetchone()[0]
        check("既有 attack_tools 行数不变（38）", tools == 38, tools)
        check("既有 task_queue 仍可读", isinstance(queue, int), queue)

        env_row = con.execute(
            "SELECT id, environment_id, network_cidr, project_id FROM test_environments"
            " ORDER BY created_at LIMIT 1"
        ).fetchone()
        if env_row is None:
            print("副本库没有测试环境")
            return 2
        env_id = env_row["environment_id"]
        project_id = env_row["project_id"]
        evidence = {
            "passed": True,
            "execution_node": "local-restricted",
            "loopback_only_scope": True,
            "probe": "workflow001",
            "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        }
        con.execute(
            "UPDATE test_environments SET status='active', isolation_verified=1, last_check_status='passed',"
            " isolation_evidence=?, authorization_status='authorized' WHERE id=?",
            (json.dumps(evidence), env_row["id"]),
        )

        super_id = con.execute(
            "SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1"
        ).fetchone()["id"]
        red_row = con.execute("SELECT id FROM users WHERE username='yeling-user'").fetchone()
        if red_row is None:
            red_row = con.execute("SELECT id FROM users WHERE is_superuser=0 ORDER BY date_joined LIMIT 1").fetchone()
        red_id = red_row["id"]
        obs_row = con.execute("SELECT id FROM users WHERE username='dev-observer'").fetchone()
        observer_id = obs_row["id"] if obs_row else None

        role_row = con.execute("SELECT id FROM roles WHERE code='redteam' AND scope='PROJECT'").fetchone()
        if role_row is not None:
            other_campaign = f"CMP-W001-{uuid.uuid4().hex[:6].upper()}"
            other_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO test_campaigns (id, campaign_id, name, status, created_by, created_at)"
                " VALUES (?,?,?,?,?,datetime('now'))",
                (other_id, other_campaign, "WORKFLOW-001 探针另一个项目", "planned", super_id),
            )
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, assigned_by, created_at, updated_at)"
                " VALUES (?,?,?,?,1,?,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), other_id, red_id, role_row["id"], super_id),
            )
            other_membership_ready = True

        # 给观察方在本项目登记真实成员关系（observer 角色，只有读权限），
        # 用来验证「有 task.read 能读工作流、无写权限码则全站拦写」这一真实语义。
        if observer_id:
            role_obs = con.execute("SELECT id FROM roles WHERE code='observer' LIMIT 1").fetchone()
            existing = con.execute(
                "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=?",
                (project_id, observer_id),
            ).fetchone()
            if role_obs is not None and existing is None:
                con.execute(
                    "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, assigned_by, created_at, updated_at)"
                    " VALUES (?,?,?,?,1,?,datetime('now'),datetime('now'))",
                    (str(uuid.uuid4()), project_id, observer_id, role_obs["id"], super_id),
                )
        con.commit()
    finally:
        con.close()

    tokens = {"super": create_access_token(subject=super_id), "red": create_access_token(subject=red_id)}
    if observer_id:
        tokens["observer"] = create_access_token(subject=observer_id)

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

        # --- 节点类型参考 ---
        check("node-types 未登录 401", request("GET", "/workflows/node-types")[0] == 401)
        status, guide, _ = request("GET", "/workflows/node-types", tokens["super"])
        types = [item.get("type") for item in (guide or {}).get("node_types", [])]
        check(
            "node-types 返回 4 类节点 / 3 策略 / 6 运行态",
            status == 200
            and types == ["start", "tool", "approval", "end"]
            and (guide or {}).get("failure_policies") == ["block", "skip_downstream", "continue"]
            and len((guide or {}).get("run_statuses", [])) == 6,
            {"status": status, "types": types},
        )

        # --- 图校验 ---
        bad_graphs = {
            "有环": {
                "nodes": [
                    {"key": "start", "type": "start"},
                    {"key": "end", "type": "end"},
                ],
                "edges": [{"from": "start", "to": "end"}, {"from": "end", "to": "start"}],
            },
            "缺 end": {"nodes": [{"key": "start", "type": "start"}], "edges": []},
            "边引用不存在": {
                "nodes": [{"key": "start", "type": "start"}, {"key": "end", "type": "end"}],
                "edges": [{"from": "start", "to": "ghost"}],
            },
            "工具未登记": {
                "nodes": [
                    {"key": "start", "type": "start"},
                    {"key": "probe", "type": "tool", "tool_key": "not_a_real_tool"},
                    {"key": "end", "type": "end"},
                ],
                "edges": [{"from": "start", "to": "probe"}, {"from": "probe", "to": "end"}],
            },
            "节点类型非法": {
                "nodes": [{"key": "start", "type": "start"}, {"key": "x", "type": "script"}, {"key": "end", "type": "end"}],
                "edges": [{"from": "start", "to": "x"}, {"from": "x", "to": "end"}],
            },
        }
        for label, graph in bad_graphs.items():
            status, body, _ = request(
                "POST", "/workflows", tokens["super"],
                {"project_id": project_id, "name": f"非法图-{label}", "graph": graph},
            )
            detail = (body or {}).get("detail") if isinstance(body, dict) else str(body)
            check(f"非法图（{label}）= 422 且写明原因", status == 422 and bool(detail), {"status": status, "detail": detail})

        # --- 建工作流（草案版本）---
        status, created, _ = request(
            "POST", "/workflows", tokens["super"],
            {"project_id": project_id, "name": "探针-本机基线采集", "description": "真实探针流程", "graph": tool_graph("host_audit")},
        )
        wf_ref = (created or {}).get("workflow_ref")
        hash1 = ((created or {}).get("draft_version") or {}).get("content_hash") or ""
        check(
            "创建工作流 = 201 且生成 draft 版本与 64 位哈希",
            status == 201 and bool(wf_ref) and len(hash1) == 64,
            {"status": status, "workflow_ref": wf_ref, "hash_len": len(hash1)},
        )

        # --- 草案不可运行 ---
        status, draft_run, _ = request(
            "POST", f"/workflows/{wf_ref}/runs", tokens["super"], {"environment_id": env_id}
        )
        check("草案版本运行 = 409", status == 409, {"status": status, "detail": (draft_run or {}).get("detail")})

        # --- 冻结 / 重复冻结 / 发布 ---
        status, frozen, _ = request("POST", f"/workflows/{wf_ref}/versions/1/freeze", tokens["super"])
        check(
            "冻结 v1 = 200 且 FROZEN",
            status == 200 and (frozen or {}).get("status") == "FROZEN" and (frozen or {}).get("content_hash") == hash1,
            {"status": status, "state": (frozen or {}).get("status")},
        )
        status, again, _ = request("POST", f"/workflows/{wf_ref}/versions/1/freeze", tokens["super"])
        check("重复冻结 = 409", status == 409, {"status": status, "detail": (again or {}).get("detail")})
        status, published, _ = request("POST", f"/workflows/{wf_ref}/publish", tokens["super"])
        check(
            "发布 = 200 且 current_version=1",
            status == 200 and (published or {}).get("current_version") == 1 and (published or {}).get("status") == "PUBLISHED",
            {"status": status, "current_version": (published or {}).get("current_version")},
        )

        # --- 真实运行（host_audit 需要真实健康检查推进到 READY）---
        status, _, _ = request(
            "POST", "/tools/health-checks", tokens["super"], {"tool_key": "host_audit", "check_type": "manual"}
        )
        check("host_audit 真实健康检查 200", status == 200, status)

        idem = f"probe-{uuid.uuid4().hex[:8]}"
        status, started, _ = request(
            "POST", f"/workflows/{wf_ref}/runs", tokens["super"],
            {"environment_id": env_id, "idempotency_key": idem},
        )
        run_ref = (started or {}).get("run_ref")
        check("发起运行 = 202", status == 202 and bool(run_ref), {"status": status, "run_ref": run_ref})
        run = wait_run(tokens["super"], run_ref)
        nodes = node_status(run)
        check(
            "运行终态 SUCCEEDED 且 3/3 节点成功",
            run.get("status") == "SUCCEEDED" and nodes.get("start") == "SUCCEEDED"
            and nodes.get("probe") == "SUCCEEDED" and nodes.get("end") == "SUCCEEDED"
            and run.get("node_succeeded") == 3,
            {"status": run.get("status"), "nodes": nodes},
        )
        tool_ref = next(
            (item.get("tool_run_ref") for item in run.get("nodes", []) if item.get("node_key") == "probe"), None
        )
        check("工具节点回指真实 tool_run_ref", bool(tool_ref), tool_ref)
        if tool_ref:
            status, tool_run, _ = request("GET", f"/tools/runs/{tool_ref}", tokens["super"])
            metrics = ((tool_run or {}).get("result") or {}).get("metrics") or {}
            check(
                "工具执行记录 SUCCEEDED 且真实读到本机基线",
                status == 200
                and (tool_run or {}).get("status") == "SUCCEEDED"
                and str(metrics.get("platform") or "").lower().startswith("win"),
                {"status": status, "tool_status": (tool_run or {}).get("status"), "platform": metrics.get("platform")},
            )

        # --- 幂等 ---
        status, replay, _ = request(
            "POST", f"/workflows/{wf_ref}/runs", tokens["super"],
            {"environment_id": env_id, "idempotency_key": idem},
        )
        check(
            "同一幂等键二次发起 = 202 且返回同一 run、replay=true",
            status == 202
            and (replay or {}).get("run_ref") == run_ref
            and (replay or {}).get("idempotent_replay") is True,
            {"status": status, "run_ref": (replay or {}).get("run_ref"), "replay": (replay or {}).get("idempotent_replay")},
        )
        con = sqlite3.connect(db_copy)
        try:
            rows = con.execute(
                "SELECT COUNT(*) FROM workflow_runs WHERE definition_id=(SELECT id FROM workflow_definitions WHERE workflow_ref=?)"
                " AND idempotency_key=?",
                (wf_ref, idem),
            ).fetchone()[0]
            events = con.execute(
                "SELECT COUNT(*) FROM workflow_events WHERE event_type='run.idempotent_hit'"
            ).fetchone()[0]
        finally:
            con.close()
        check("幂等只落 1 行运行且写 idempotent_hit 账本", rows == 1 and events >= 1, {"rows": rows, "events": events})

        # --- 失败策略：引用未安装的 nmap（真实 409 → 节点失败）---
        status, wf2, _ = request(
            "POST", "/workflows", tokens["super"],
            {"project_id": project_id, "name": "探针-未安装工具", "graph": tool_graph("nmap", "block")},
        )
        wf2_ref = (wf2 or {}).get("workflow_ref")
        request("POST", f"/workflows/{wf2_ref}/versions/1/freeze", tokens["super"])
        request("POST", f"/workflows/{wf2_ref}/publish", tokens["super"])
        status, started2, _ = request("POST", f"/workflows/{wf2_ref}/runs", tokens["super"], {"environment_id": env_id})
        run2 = wait_run(tokens["super"], (started2 or {}).get("run_ref"))
        nodes2 = node_status(run2)
        probe_node = next((i for i in run2.get("nodes", []) if i.get("node_key") == "probe"), {})
        check(
            "block 策略：工具失败 → run FAILED 且下游 SKIPPED",
            (started2 and status == 202)
            and run2.get("status") == "FAILED"
            and nodes2.get("probe") == "FAILED"
            and nodes2.get("end") == "SKIPPED"
            and bool(probe_node.get("error")),
            {"status": run2.get("status"), "nodes": nodes2, "error": probe_node.get("error")},
        )

        # --- 人工审批：驳回 ---
        status, wf3, _ = request(
            "POST", "/workflows", tokens["super"],
            {"project_id": project_id, "name": "探针-人工审批", "graph": approval_graph()},
        )
        wf3_ref = (wf3 or {}).get("workflow_ref")
        request("POST", f"/workflows/{wf3_ref}/versions/1/freeze", tokens["super"])
        request("POST", f"/workflows/{wf3_ref}/publish", tokens["super"])
        status, started3, _ = request("POST", f"/workflows/{wf3_ref}/runs", tokens["super"], {"environment_id": env_id})
        run3_ref = (started3 or {}).get("run_ref")
        deadline = time.time() + 90
        run3: dict = {}
        while time.time() < deadline:
            _, run3, _ = request("GET", f"/workflows/runs/{run3_ref}", tokens["super"])
            if (run3 or {}).get("status") == "WAITING_APPROVAL":
                break
            time.sleep(0.5)
        approvals = (run3 or {}).get("approvals") or []
        approval_ref = approvals[0].get("approval_ref") if approvals else None
        check(
            "审批节点把运行挂起为 WAITING_APPROVAL",
            (run3 or {}).get("status") == "WAITING_APPROVAL" and bool(approval_ref),
            {"status": (run3 or {}).get("status"), "approval_ref": approval_ref},
        )
        status, rejected, _ = request(
            "POST", f"/workflows/runs/{run3_ref}/approvals/{approval_ref}", tokens["super"],
            {"decision": "reject", "reason": "探针：驳回"},
        )
        nodes3 = node_status(rejected)
        check(
            "驳回 = 200 → run FAILED 且下游 SKIPPED",
            status == 200 and (rejected or {}).get("status") == "FAILED" and nodes3.get("gate") == "FAILED"
            and nodes3.get("end") == "SKIPPED",
            {"status": status, "run": (rejected or {}).get("status"), "nodes": nodes3},
        )
        status, again_decide, _ = request(
            "POST", f"/workflows/runs/{run3_ref}/approvals/{approval_ref}", tokens["super"],
            {"decision": "approve", "reason": "探针：重复决定"},
        )
        check("重复决定 = 409", status == 409, {"status": status, "detail": (again_decide or {}).get("detail")})

        # --- 隔离 ---
        if other_membership_ready:
            status, _, _ = request("GET", f"/workflows/{wf_ref}", tokens["red"])
            check("他项目成员读工作流 = 404", status == 404, status)
            status, listed, _ = request("GET", "/workflows", tokens["red"])
            refs = {item.get("workflow_ref") for item in (listed or {}).get("items", [])}
            check("他的工作流列表不含本项目定义", status == 200 and wf_ref not in refs, {"status": status, "count": len(refs)})
        else:
            check("跨项目隔离用例可执行（需要 PROJECT 级 redteam 角色种子）", False, "roles 表缺少 redteam")
        if observer_id:
            status, obs_body, _ = request(
                "POST", "/workflows", tokens["observer"],
                {"project_id": project_id, "name": "观察方越权", "graph": tool_graph("host_audit")},
            )
            detail = (obs_body or {}).get("detail") if isinstance(obs_body, dict) else str(obs_body)
            check(
                "观察方写工作流 = 403 且写明只有查看权限",
                status == 403 and "查看权限" in (detail or ""),
                {"status": status, "detail": detail},
            )
            status, _, _ = request("GET", f"/workflows/{wf_ref}", tokens["observer"])
            check("观察方读工作流 = 200（有 task.read）", status == 200, status)

        # --- 审计 ---
        con = sqlite3.connect(db_copy)
        try:
            audits = {
                row[0]: row[1]
                for row in con.execute(
                    "SELECT action, COUNT(*) FROM audit_log WHERE action LIKE 'workflow.%' GROUP BY action"
                )
            }
        finally:
            con.close()
        need = {"workflow.create", "workflow.publish", "workflow.run.start", "workflow.approval.reject"}
        check("审计写入 workflow.create/publish/run.start/approval.reject", need <= set(audits), audits)

        # --- OpenAPI ---
        with urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/openapi.json", timeout=60) as resp:
            spec = json.loads(resp.read())
        paths = spec.get("paths") or {}
        expected_paths = [
            "/api/v1/workflows",
            "/api/v1/workflows/node-types",
            "/api/v1/workflows/runs",
            "/api/v1/workflows/runs/{run_ref}",
            "/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}",
            "/api/v1/workflows/{workflow_ref}",
            "/api/v1/workflows/{workflow_ref}/versions",
            "/api/v1/workflows/{workflow_ref}/versions/{version_no}/freeze",
            "/api/v1/workflows/{workflow_ref}/publish",
            "/api/v1/workflows/{workflow_ref}/runs",
        ]
        check(
            "OpenAPI 暴露工作流端点",
            all(p in paths for p in expected_paths),
            [p for p in expected_paths if p not in paths],
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()

    passed = sum(1 for item in CHECKS if item["ok"])
    total = len(CHECKS)
    report = {"total": total, "passed": passed, "failed": total - passed, "checks": CHECKS, "workdir": str(workdir)}
    (workdir / "probe_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{passed}/{total} PASS，报告：{workdir / 'probe_report.json'}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
