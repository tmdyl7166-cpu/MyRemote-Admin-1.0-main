"""TASK-TOOL-001 专项测试：工具 15 态状态机 + 统一执行引擎真实运行（迁移 0033）

覆盖（全部基于 conftest 临时 sqlite、真实 HTTP、真实子进程 / 真实网络握手，不用 mock 结果）：

1. 迁移 0033 独立库升 / 降 / 再升，列、表、索引与 4 个内置工具种子真实存在；
2. 状态机：非法迁移被拒（409 + `rejected` 账本行）、系统动作不接受人工提交、
   READY 才能执行、DISABLED 立即不可执行、迁移账本记录操作人；
3. 健康检查真实驱动状态机：内置适配器检查通过 → READY；未装 nmap → 保持/降级而不是 READY；
4. 真实执行：本机起 HTTP 服务 → `http_probe` 真实请求并落 run（状态码/正文哈希/安全头发现）；
5. 越界保护：请求主机与已登记目标不一致 → BLOCKED，不是 SUCCEEDED；
6. `dns_probe` 真实解析 localhost；`tls_probe` 对临时自签证书服务真实握手（自签 → verified=False）；
7. `host_audit` 真实读取本机基线（平台/管理员/防火墙字段存在）；
8. CLI 工具未安装 → BLOCKED + 原文原因，绝不写 SUCCEEDED；
9. 产物完整性：`GET /tools/runs/{ref}` 的 `integrity` 复算磁盘哈希，全部 ok；
10. 权限与隔离：未登录 401、红方 403、跨项目 run 详情 404、非法状态迁移 409。
"""

from __future__ import annotations

import http.server
import ipaddress
import socket
import ssl
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import pytest
import sqlite3
from alembic import command
from sqlalchemy import select

from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, head_revision, run_migrations
from backend.db.models import (
    AttackTools,
    EnvironmentTargets,
    ProjectMemberships,
    Roles,
    TestCampaigns,
    TestEnvironments,
    ToolExecutionRuns,
    ToolStateEvents,
    Users,
)
from backend.services import tool_health, tool_run, tool_state
from backend.tests import factories

HEAD = head_revision()
PREVIOUS = "0032_node_dispatch_generation"
BUILTIN_KEYS = ("http_probe", "dns_probe", "tls_probe", "host_audit")

# 这两个是 ORM 模型而不是测试类，避免 pytest 误收集
TestCampaigns.__test__ = False
TestEnvironments.__test__ = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, role: str = "observer") -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@tool001.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=False,
        is_active=True,
        role=role,
        permissions=[],
        date_joined=_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _grant(db, project, user, role_code: str) -> None:
    role = db.scalar(select(Roles).where(Roles.code == role_code))
    assert role is not None
    db.add(
        ProjectMemberships(
            id=str(uuid.uuid4()),
            campaign_id=project.id,
            user_id=user.id,
            role_id=role.id,
            is_active=True,
            assigned_by=None,
        )
    )
    db.commit()


def _tool(db, tool_key: str) -> AttackTools:
    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == tool_key))
    assert tool is not None, f"工具种子缺失: {tool_key}"
    return tool


def _to_ready(db, tool_key: str) -> AttackTools:
    """把工具真实推进到 READY（通过健康检查，不直接写状态）。"""
    tool_health.run_health_check(db, tool_key, check_type="manual")
    db.expire_all()
    tool = _tool(db, tool_key)
    assert tool_state.current_state(tool) == "READY", tool_state.current_state(tool)
    return tool


def _reset_to_installed(db, tool_key: str) -> AttackTools:
    """用合法迁移链把工具复位到 INSTALLED（不直接写 lifecycle_state 字段）。

    同一个测试库在全量跑里会被别的用例改状态（例如健康检查把内置工具推到 READY），
    所以断言"初始 INSTALLED 语义"前必须显式复位，否则会依赖用例执行顺序。
    """
    tool = _tool(db, tool_key)
    state = tool_state.current_state(tool)
    if state == "INSTALLED":
        return tool
    if state in ("READY", "DEGRADED", "HEALTH_CHECKING", "UPDATE_PENDING", "UPDATE_PENDING"):
        tool_state.transition(db, tool, "disable", system=True, reason="测试复位：先禁用")
        state = "DISABLED"
    if state == "DISABLED":
        tool_state.transition(db, tool, "enable", system=True, reason="测试复位：解除禁用")
        state = "REGISTERED"
    if state in ("REGISTERED", "CONFIG_REQUIRED", "FAILED"):
        tool_state.transition(db, tool, "request_install", system=True, reason="测试复位：重新安装")
        tool_state.transition(db, tool, "begin_install", system=True, reason="测试复位：开始安装")
        tool_state.transition(
            db,
            tool,
            "install_ok",
            system=True,
            reason="测试复位：安装完成",
            updates={"installed_version": "reset"},
        )
    db.expire_all()
    tool = _tool(db, tool_key)
    assert tool_state.current_state(tool) == "INSTALLED", tool_state.current_state(tool)
    return tool


# ---------------------------------------------------------------------------
# 0. 真实本地 HTTP / TLS 服务（供适配器真实访问）
# ---------------------------------------------------------------------------


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - 标准库回调名
        body = b"tool001-http-probe-ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # noqa: D401 - 静默
        return


@pytest.fixture()
def http_target_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def _make_self_signed_cert(tmp_path: Path) -> tuple[Path, Path]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "tool001.local")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now.replace(year=now.year + 1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("tool001.local")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "server.crt"
    key_path = tmp_path / "server.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


@pytest.fixture()
def tls_target_server(tmp_path):
    cert_path, key_path = _make_self_signed_cert(tmp_path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    port = listener.getsockname()[1]
    stop = threading.Event()

    def _serve():
        listener.settimeout(0.5)
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                with context.wrap_socket(conn, server_side=True) as tls_conn:
                    tls_conn.recv(1024)
            except Exception:  # noqa: BLE001 - 探测方会主动断链
                pass

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        stop.set()
        thread.join(timeout=3)
        listener.close()


# ---------------------------------------------------------------------------
# 1. 迁移
# ---------------------------------------------------------------------------


def test_migration_0033_roundtrip(tmp_path):
    db_path = tmp_path / "tool0033.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == HEAD
    # 本用例只验证 0033 这一段：head 会随新迁移前移（0034 起不再写死版本号），
    # 先降级到 0033 再按 0033 的结构断言。
    cfg_head = build_alembic_config(url)
    command.downgrade(cfg_head, "0033_tool_state_machine_runs")

    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"tool_state_events", "tool_execution_runs"} <= tables
        cols = {row[1] for row in con.execute("PRAGMA table_info(attack_tools)")}
        assert {
            "lifecycle_state",
            "state_changed_at",
            "state_changed_by",
            "enabled",
            "installed_version",
            "install_method",
            "platforms",
            "dependencies",
            "input_schema",
            "output_schema",
            "timeout_seconds",
            "resource_budget",
            "required_capabilities",
            "health_check_method",
            "artifact_hash",
            "last_error",
        } <= cols
        seeded = {
            row[0]: row[1]
            for row in con.execute(
                "SELECT tool_key, lifecycle_state FROM attack_tools WHERE tool_key IN "
                "('http_probe','dns_probe','tls_probe','host_audit')"
            )
        }
        assert set(seeded) == set(BUILTIN_KEYS)
        assert set(seeded.values()) == {"INSTALLED"}
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "ix_tool_execution_runs_run_ref" in indexes
        assert "ix_tool_state_events_event_ref" in indexes
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "tool_execution_runs" not in tables
        assert "tool_state_events" not in tables
        cols = {row[1] for row in con.execute("PRAGMA table_info(attack_tools)")}
        assert "lifecycle_state" not in cols
        left = {row[0] for row in con.execute("SELECT tool_key FROM attack_tools")}
        assert not (set(BUILTIN_KEYS) & left), "降级必须撤掉本迁移种入的内置工具行"
        # 不能带走既有工具台账
        assert "nmap" in left
    finally:
        con.close()

    assert run_migrations(url, backup=False) == HEAD


# ---------------------------------------------------------------------------
# 2. 状态机规则
# ---------------------------------------------------------------------------


def test_illegal_transition_is_rejected_and_recorded(db):
    tool = _reset_to_installed(db, "http_probe")
    assert tool_state.current_state(tool) == "INSTALLED"
    with pytest.raises(tool_state.IllegalTransition):
        tool_state.transition(db, tool, "provide_config", reason="INSTALLED 状态下不该能补配置")
    db.expire_all()
    events = db.scalars(
        select(ToolStateEvents).where(ToolStateEvents.tool_pk == tool.id).order_by(ToolStateEvents.created_at.desc())
    ).all()
    assert events and events[0].result == "rejected"
    assert events[0].action == "provide_config"
    assert events[0].error and "不允许" in events[0].error
    assert tool_state.current_state(_tool(db, "http_probe")) == "INSTALLED"


def test_system_action_rejected_when_submitted_manually(db, superuser):
    """系统动作（如 install_ok）不接受人工提交，同样留 rejected 账本行。"""
    tool = _reset_to_installed(db, "dns_probe")
    with pytest.raises(tool_state.IllegalTransition) as excinfo:
        tool_state.transition(db, tool, "install_ok", actor=superuser, reason="手工宣布安装成功")
    assert "系统触发" in str(excinfo.value)
    db.expire_all()
    events = db.scalars(
        select(ToolStateEvents).where(ToolStateEvents.tool_pk == tool.id).order_by(ToolStateEvents.created_at.desc())
    ).all()
    assert events[0].result == "rejected" and events[0].action == "install_ok"
    assert tool_state.current_state(_tool(db, "dns_probe")) == "INSTALLED"


def test_ready_only_after_health_check_and_disable_blocks_execution(db, superuser):
    tool = _reset_to_installed(db, "tls_probe")
    ok, reason = tool_state.can_execute(tool)
    assert ok is False and "INSTALLED" in (reason or "")

    tool = _to_ready(db, "tls_probe")
    ok, reason = tool_state.can_execute(tool)
    assert ok is True and reason is None

    event = tool_state.transition(db, tool, "disable", actor=superuser, reason="测试禁用")
    assert event.to_state == "DISABLED"
    db.expire_all()
    tool = _tool(db, "tls_probe")
    assert tool.enabled is False
    ok, reason = tool_state.can_execute(tool)
    assert ok is False and "禁用" in (reason or "")

    tool_state.transition(db, tool, "enable", actor=superuser, reason="恢复")
    db.expire_all()
    tool = _tool(db, "tls_probe")
    assert tool_state.current_state(tool) == "REGISTERED"
    assert tool.enabled is True


# ---------------------------------------------------------------------------
# 3. 健康检查真实驱动状态
# ---------------------------------------------------------------------------


def test_health_check_promotes_builtin_tool_to_ready(db, superuser):
    row = tool_health.run_health_check(db, "http_probe", actor=superuser, check_type="manual")
    assert row.installation_status in ("installed", "INSTALLED", "builtin")
    assert row.adapter_status == "ADAPTER_READY"
    db.expire_all()
    tool = _tool(db, "http_probe")
    assert tool_state.current_state(tool) == "READY"
    assert tool.installed_version
    events = db.scalars(
        select(ToolStateEvents).where(ToolStateEvents.tool_pk == tool.id).order_by(ToolStateEvents.created_at.asc())
    ).all()
    assert [e.to_state for e in events][-2:] == ["HEALTH_CHECKING", "READY"]


def test_health_check_never_marks_missing_cli_tool_ready(db, superuser):
    row = tool_health.run_health_check(db, "nmap", actor=superuser, check_type="manual")
    assert row.ready is False
    db.expire_all()
    tool = _tool(db, "nmap")
    assert tool_state.current_state(tool) != "READY"


# ---------------------------------------------------------------------------
# 4. 真实执行（本机服务）
# ---------------------------------------------------------------------------


def _run_and_wait(ref: str, timeout: float = 40.0) -> ToolExecutionRuns:
    run = tool_run.wait_for_run(ref, timeout=timeout)
    assert run is not None, f"run {ref} 未在 {timeout}s 内进入终态"
    return run


def test_http_probe_real_request_writes_run_and_artifacts(db, superuser, http_target_server):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser, address="127.0.0.1", port=http_target_server)
    _to_ready(db, "http_probe")
    tool = _tool(db, "http_probe")

    run = tool_run.enqueue_run(db, tool, environment=env, target=target, project=project, params={}, actor=superuser)
    assert run.status == "QUEUED"
    done = _run_and_wait(run.run_ref)
    assert done.status == "SUCCEEDED", done.error
    result = done.result
    assert result["contract_version"] == "tool-result/1.0"
    assert result["status"] == "executed"
    assert result["metrics"]["status_code"] == 200
    assert result["metrics"]["body_bytes"] == len(b"tool001-http-probe-ok")
    assert any(item["kind"] == "http_header_missing" for item in result["findings"])
    assert done.artifacts and done.artifacts[0]["integrity"] is True
    assert (tool_run.tool_run_root() / done.run_ref / done.artifacts[0]["file"]).exists()

    integrity = tool_run.verify_artifacts(done)
    assert integrity["total"] == len(done.artifacts)
    assert integrity["failed"] == 0


def test_http_probe_blocks_out_of_target_host(db, superuser):
    """请求主机与已登记目标不一致 → BLOCKED（不是 SUCCEEDED），错误原文写清原因。"""
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser, address="127.0.0.1", port=8000)
    _to_ready(db, "http_probe")
    tool = _tool(db, "http_probe")

    run = tool_run.enqueue_run(
        db,
        tool,
        environment=env,
        target=target,
        project=project,
        params={"url": "http://example.com/"},
        actor=superuser,
    )
    done = _run_and_wait(run.run_ref)
    assert done.status == "BLOCKED", (done.status, done.error)
    assert "不一致" in (done.error or "")
    assert done.result["status"] == "blocked"


def test_dns_probe_resolves_localhost(db, superuser):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    _to_ready(db, "dns_probe")
    tool = _tool(db, "dns_probe")

    run = tool_run.enqueue_run(
        db, tool, environment=env, target=None, project=project, params={"name": "localhost", "record_types": ["A"]}, actor=superuser
    )
    done = _run_and_wait(run.run_ref)
    assert done.status == "SUCCEEDED", done.error
    records = done.result["metrics"]["records"]["A"]
    assert "127.0.0.1" in records
    assert done.result["metrics"]["total_records"] >= 1


def test_tls_probe_real_handshake_on_self_signed(db, superuser, tls_target_server):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(
        db, env, superuser, address="127.0.0.1", port=tls_target_server, protocol="https"
    )
    _to_ready(db, "tls_probe")
    tool = _tool(db, "tls_probe")

    run = tool_run.enqueue_run(db, tool, environment=env, target=target, project=project, params={}, actor=superuser)
    done = _run_and_wait(run.run_ref)
    assert done.status == "SUCCEEDED", done.error
    metrics = done.result["metrics"]
    assert metrics["protocol"] in ("TLSv1.2", "TLSv1.3")
    assert metrics["verified"] is False, "自签证书不该被当成受信任"
    assert metrics["days_left"] is not None and metrics["days_left"] > 0
    kinds = {item["kind"] for item in done.result["findings"]}
    assert "tls_certificate_untrusted" in kinds
    assert len(done.artifacts) >= 1


def test_host_audit_reads_real_machine_baseline(db, superuser):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    _to_ready(db, "host_audit")
    tool = _tool(db, "host_audit")

    run = tool_run.enqueue_run(db, tool, environment=env, target=None, project=project, params={}, actor=superuser)
    done = _run_and_wait(run.run_ref)
    assert done.status == "SUCCEEDED", done.error
    metrics = done.result["metrics"]
    assert metrics["platform"] in ("windows", "linux", "darwin")
    assert "is_admin" in metrics
    assert metrics["hostname"]
    assert done.artifacts and done.artifacts[0]["bytes"] > 0


def test_cli_tool_without_binary_is_blocked_not_success(db, superuser):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    # nmap 未安装：先让它进 READY（伪造不了，用真实健康检查会保持非 READY），
    # 因此这里直接验证"非 READY 工具入队即 409"，再验证执行期拦截路径。
    with pytest.raises(tool_run.ToolNotReady):
        tool_run.enqueue_run(db, _tool(db, "nmap"), environment=env, target=None, project=project, params={}, actor=superuser)


def test_run_status_never_success_when_adapter_blocks(db, superuser):
    """把 nmap 强行推进 READY（模拟"台账以为能跑"），执行期必须被真实拦截成 BLOCKED。"""
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser, address="127.0.0.1", port=8000)
    tool = _tool(db, "nmap")
    tool_state.transition(db, tool, "sync_detected", system=True, updates={"installed_version": "fake"})
    tool_state.transition(db, tool, "begin_health_check", system=True)
    tool_state.transition(db, tool, "health_ok", system=True)
    db.expire_all()
    tool = _tool(db, "nmap")
    assert tool_state.current_state(tool) == "READY"

    run = tool_run.enqueue_run(
        db, tool, environment=env, target=target, project=project, params={"ports": "1-10"}, actor=superuser
    )
    done = _run_and_wait(run.run_ref)
    assert done.status == "BLOCKED", (done.status, done.error)
    assert "nmap" in (done.error or "") and ("未找到" in (done.error or "") or "未安装" in (done.error or "")), done.error
    db.expire_all()
    nmap = _tool(db, "nmap")
    events = db.scalars(
        select(ToolStateEvents).where(ToolStateEvents.tool_pk == nmap.id).order_by(ToolStateEvents.id.asc())
    ).all()
    trail = [(e.action, e.from_state, e.to_state, e.result) for e in events]
    assert nmap.lifecycle_state == "CONFIG_REQUIRED", f"执行被拦截后必须降级状态，账本：{trail}"


# ---------------------------------------------------------------------------
# 5. API：权限、隔离、状态机入口、run 查询
# ---------------------------------------------------------------------------


@pytest.fixture()
def world(db, superuser):
    project = factories.make_project(db, superuser)
    red = _user(db, f"red-{uuid.uuid4().hex[:6]}", role="redteam")
    _grant(db, project, red, "redteam")
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser, address="127.0.0.1", port=8000)
    other_project = factories.make_project(db, superuser)
    other_env = factories.make_environment(db, other_project, superuser)
    return {
        "project": project,
        "red": red,
        "env": env,
        "target": target,
        "other_project": other_project,
        "other_env": other_env,
    }


def test_state_machine_endpoint_requires_login(client, superuser):
    assert client.get("/api/v1/tools/state-machine").status_code == 401
    ok = client.get("/api/v1/tools/state-machine", headers=factories.auth_headers(superuser))
    assert ok.status_code == 200
    assert len(ok.json()["states"]) == 15


def test_state_endpoint_and_action_permissions(client, db, world, superuser):
    machine = client.get("/api/v1/tools/state-machine", headers=factories.auth_headers(superuser))
    assert machine.status_code == 200
    assert len(machine.json()["states"]) == 15
    assert machine.json()["executable_states"] == ["READY"]

    state = client.get("/api/v1/tools/http_probe/state", headers=factories.auth_headers(superuser))
    assert state.status_code == 200, state.text
    body = state.json()
    assert body["lifecycle_state"] in ("INSTALLED", "READY")
    assert isinstance(body["allowed_actions"], list)

    denied = client.post(
        "/api/v1/tools/http_probe/state",
        json={"action": "begin_health_check", "reason": "x"},
        headers=factories.auth_headers(world["red"]),
    )
    assert denied.status_code == 403, denied.text

    illegal = client.post(
        "/api/v1/tools/http_probe/state",
        json={"action": "provide_config", "reason": "乱跳"},
        headers=factories.auth_headers(superuser),
    )
    assert illegal.status_code == 409, illegal.text
    assert "不允许" in illegal.json()["detail"]

    system_only = client.post(
        "/api/v1/tools/http_probe/state",
        json={"action": "install_ok", "reason": "手工宣布安装完成"},
        headers=factories.auth_headers(superuser),
    )
    assert system_only.status_code == 409, system_only.text
    assert "系统触发" in system_only.json()["detail"]


def test_create_run_endpoint_requires_ready_and_writes_run(client, db, world, superuser, http_target_server):
    # 先把 http_probe 真实推进到 READY（走健康检查，不写死状态）
    checked = client.post(
        "/api/v1/tools/health-checks",
        json={"tool_key": "http_probe", "check_type": "manual"},
        headers=factories.auth_headers(superuser),
    )
    assert checked.status_code == 200, checked.text

    target = factories.make_target(db, world["env"], superuser, address="127.0.0.1", port=http_target_server)
    created = client.post(
        "/api/v1/tools/http_probe/runs",
        json={"environment_id": world["env"].environment_id, "target_id": target.target_id, "params": {}},
        headers=factories.auth_headers(superuser),
    )
    assert created.status_code == 202, created.text
    run_ref = created.json()["run_ref"]
    assert run_ref.startswith("TRUN-")

    done = _run_and_wait(run_ref)
    assert done.status == "SUCCEEDED", done.error

    detail = client.get(f"/api/v1/tools/runs/{run_ref}", headers=factories.auth_headers(superuser))
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["status"] == "SUCCEEDED"
    assert payload["result"]["metrics"]["status_code"] == 200
    assert payload["integrity"]["failed"] == 0

    # 观察方没有 tool.read（全局角色权限）→ 403，不是 404：连工具台账都读不到
    observer = _user(db, f"obs-{uuid.uuid4().hex[:6]}", role="observer")
    denied = client.get(f"/api/v1/tools/runs/{run_ref}", headers=factories.auth_headers(observer))
    assert denied.status_code == 403, denied.text

    # 红方有 tool.read，但只属于另一个项目 → 404（不泄露对象是否存在，也不跨项目可见）
    outsider = _user(db, f"out-{uuid.uuid4().hex[:6]}", role="redteam")
    _grant(db, world["other_project"], outsider, "redteam")
    hidden = client.get(f"/api/v1/tools/runs/{run_ref}", headers=factories.auth_headers(outsider))
    assert hidden.status_code == 404, hidden.text

    # 同一 outsider 在自己项目里也看不到这次 run（列表里同样隔离）
    own_list = client.get("/api/v1/tools/runs", headers=factories.auth_headers(outsider))
    assert own_list.status_code == 200, own_list.text
    assert run_ref not in {item["run_ref"] for item in own_list.json()["items"]}, "跨项目 run 泄漏到列表"

    # 未登录 401
    assert client.get(f"/api/v1/tools/runs/{run_ref}").status_code == 401


def test_create_run_rejects_disabled_tool(client, db, world, superuser):
    disabled = client.post(
        "/api/v1/tools/dns_probe/state",
        json={"action": "disable", "reason": "api 测试禁用"},
        headers=factories.auth_headers(superuser),
    )
    assert disabled.status_code == 200, disabled.text
    created = client.post(
        "/api/v1/tools/dns_probe/runs",
        json={"environment_id": world["env"].environment_id, "params": {"name": "localhost"}},
        headers=factories.auth_headers(superuser),
    )
    assert created.status_code == 409, created.text
    assert "禁用" in created.json()["detail"] or "READY" in created.json()["detail"]
