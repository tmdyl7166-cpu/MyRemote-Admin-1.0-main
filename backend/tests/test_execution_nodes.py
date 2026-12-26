"""TASK-NODE-001 专项测试：执行节点注册、心跳、状态判定与隔离（迁移 0030）

覆盖：

1. 迁移 0030 独立库升 / 降 / 再升：两张表、字段与索引真实存在，降级不带走 0029 的表；
2. 注册：明文令牌只返回一次、库里只有 sha256 摘要与尾部提示、初始状态"从未心跳"；
3. 心跳：正确令牌 → 在线 + 占用/可用槽位；错误令牌 401；无法伪造在线；
4. 心跳超时：把 `last_heartbeat_at` 改成 5 分钟前 → 计算状态 `heartbeat_timeout`，
   列表过滤与汇总如实反映，且**不修改数据库里的心跳事实**；
5. 停用：心跳 403、状态保持 disabled、恢复需先解除停用；不能人工设为 online（422）；
6. 项目隔离：项目 A 的节点对项目 A 成员可见、对项目 B 成员 404，列表不含；
   平台级节点对两者都可见；
7. 轮换令牌：旧令牌立即失效、新令牌可用、事件与审计可复核；
8. HTTP 权限：未登录 401、红方创建 403、超管创建 201，响应不含 token_hash。

全部断言基于 conftest 临时 sqlite + 真实 HTTP（TestClient）。
"""

import hashlib
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from sqlalchemy import select

from backend.core.security import hash_password
from backend.db.base import SessionLocal
from backend.db.migrate import build_alembic_config, head_revision, run_migrations
from backend.db.models import AuditLog, ExecutionNodeEvents, ExecutionNodes, Users
from backend.services import execution_nodes as service
from backend.tests import factories

HEAD = head_revision()
PREVIOUS = "0029_tool_health_checks"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, role: str = "observer") -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@node.test",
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


def _register(db, superuser, **kwargs):
    payload = {
        "name": "测试节点",
        "node_type": "local",
        "host": "127.0.0.1",
        "max_concurrency": 2,
    }
    payload.update(kwargs)
    return service.register_node(db, actor=superuser, **payload)


# ---------------------------------------------------------------------------
# 1. 迁移
# ---------------------------------------------------------------------------


def test_migration_0030_roundtrip_on_isolated_database(tmp_path):
    db_path = tmp_path / "node0030.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == HEAD

    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"execution_nodes", "execution_node_events"} <= tables
        cols = {row[1] for row in con.execute("PRAGMA table_info(execution_nodes)")}
        assert {
            "node_ref", "name", "node_type", "host", "os_name", "arch", "agent_version",
            "status", "capability_tags", "declared_tools", "max_concurrency", "running_tasks",
            "project_id", "token_hash", "token_hint", "token_rotated_at", "last_heartbeat_at",
            "notes", "created_by", "created_at", "updated_at",
        } <= cols
        event_cols = {row[1] for row in con.execute("PRAGMA table_info(execution_node_events)")}
        assert {"node_pk", "event_id", "event_type", "actor_id", "detail", "created_at"} <= event_cols
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {
            "ix_execution_nodes_project_id",
            "ix_execution_nodes_status",
            "ix_execution_nodes_last_heartbeat_at",
            "ix_execution_node_events_node_pk",
            "ix_execution_node_events_created_at",
        } <= indexes
        # 权限码 49 → 51，且只给超管 node.manage
        codes = {
            row[0] for row in con.execute("SELECT codename FROM permissions").fetchall()
        }
        assert {"node.read", "node.manage"} <= codes
        # head 已随 0036 增加到 54；本迁移仍只新增 node.read/node.manage，下面单独校验授权角色
        assert len(codes) == 54
        manage_rows = con.execute(
            "SELECT r.code FROM role_permissions rp "
            "JOIN permissions p ON p.id = rp.permission_id "
            "JOIN roles r ON r.id = rp.role_id WHERE p.codename = 'node.manage'"
        ).fetchall()
        assert [row[0] for row in manage_rows] == ["superadmin"]
        read_roles = {
            row[0]
            for row in con.execute(
                "SELECT r.code FROM role_permissions rp "
                "JOIN permissions p ON p.id = rp.permission_id "
                "JOIN roles r ON r.id = rp.role_id WHERE p.codename = 'node.read'"
            ).fetchall()
        }
        assert {"superadmin", "redteam", "blueteam", "observer"} <= read_roles
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "execution_nodes" not in tables
        assert "execution_node_events" not in tables
        # 降级不能带走工具健康检查（只删自己建的表与权限码）
        assert "tool_health_checks" in tables
        codes = {row[0] for row in con.execute("SELECT codename FROM permissions").fetchall()}
        assert not ({"node.read", "node.manage"} & codes)
    finally:
        con.close()

    assert run_migrations(url, backup=False) == HEAD


# ---------------------------------------------------------------------------
# 2. 注册：令牌只出现一次
# ---------------------------------------------------------------------------


def test_register_returns_token_once_and_stores_only_hash(db, superuser):
    node, plaintext = _register(db, superuser, capability_tags=["local", "nmap"], max_concurrency=3)

    assert node.node_ref.startswith("NODE-")
    assert plaintext.startswith("nodetok_")
    assert node.token_hint == plaintext[-6:]
    assert node.token_hash == hashlib.sha256(plaintext.encode("utf-8")).hexdigest()

    state = service.effective_status(node)
    assert state["status"] == "offline"
    assert state["heartbeat_age_seconds"] is None
    assert "从未" in state["reason"]

    data = service.node_to_dict(node)
    assert "token" not in data and "token_hash" not in data
    assert data["token_hint"] == f"…{plaintext[-6:]}"
    assert data["capability_tags"] == ["local", "nmap"]
    assert data["available_slots"] == 3

    events = service.list_events(db, node)
    assert [event.event_type for event in events] == ["registered"]
    assert plaintext not in str(events[0].detail)

    # 明文不落库：整行任何字段都不应包含明文
    row = db.scalar(select(ExecutionNodes).where(ExecutionNodes.node_ref == node.node_ref))
    assert plaintext not in str(row.__dict__)


def test_register_rejects_bad_type_and_concurrency(db, superuser):
    with pytest.raises(service.UnknownNodeType):
        _register(db, superuser, node_type="kubernetes")
    with pytest.raises(ValueError):
        _register(db, superuser, max_concurrency=0)
    with pytest.raises(ValueError):
        _register(db, superuser, project_id="PRJ-NOT-EXIST")


# ---------------------------------------------------------------------------
# 3. 心跳
# ---------------------------------------------------------------------------


def test_heartbeat_marks_online_and_reports_slots(db, superuser):
    node, token = _register(db, superuser, max_concurrency=4)

    node = service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=3, agent_version="0.1.0")
    assert node.status == "online"
    assert node.running_tasks == 3
    assert service.available_slots(node) == 1
    state = service.effective_status(node)
    assert state["status"] == "online"
    assert state["stale"] is False
    assert state["heartbeat_age_seconds"] is not None and state["heartbeat_age_seconds"] >= 0

    kinds = [event.event_type for event in service.list_events(db, node)]
    assert "heartbeat" in kinds

    # 第二次心跳不应再加一条"恢复在线"事件（避免噪音），但事实字段会更新
    before = len(kinds)
    node = service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=1)
    assert node.running_tasks == 1
    assert len(service.list_events(db, node)) == before


def test_heartbeat_rejects_wrong_token(db, superuser):
    node, _token = _register(db, superuser)
    with pytest.raises(service.InvalidNodeToken):
        service.heartbeat(db, node_ref=node.node_ref, token="nodetok_wrong")
    # 不存在与令牌错误返回同一异常，避免探测
    with pytest.raises(service.InvalidNodeToken):
        service.heartbeat(db, node_ref="NODE-DOESNOTEXIST", token="nodetok_wrong")


def test_heartbeat_timeout_is_computed_not_written(db, superuser):
    node, token = _register(db, superuser)
    node = service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=0)

    # 直接改事实时间，模拟"5 分钟没有心跳"
    node.last_heartbeat_at = _now() - timedelta(seconds=300)
    db.commit()
    db.refresh(node)

    state = service.effective_status(node)
    assert state["status"] == "heartbeat_timeout"
    assert state["stale"] is True
    assert state["heartbeat_age_seconds"] >= 299
    assert "超过" in state["reason"]
    # 读取不会改库：数据库里仍然是配置状态 online（这是"配置的期望"，不是真实在线）
    db.refresh(node)
    assert node.status == "online"

    summary = service.summarize([node])
    assert summary["by_status"]["heartbeat_timeout"] == 1
    assert summary["by_status"]["online"] == 0
    assert summary["available_slots"] == node.max_concurrency


# ---------------------------------------------------------------------------
# 4. 停用 / 排空 / 解除
# ---------------------------------------------------------------------------


def test_disabled_node_cannot_heartbeat_and_cannot_be_faked_online(db, superuser):
    node, token = _register(db, superuser)
    node = service.set_status(db, node, status="disabled", actor=superuser, note="维护")
    assert node.status == "disabled"

    with pytest.raises(service.NodeDisabled):
        service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=1)
    db.rollback()
    db.refresh(node)
    assert node.status == "disabled"
    assert service.effective_status(node)["status"] == "disabled"

    with pytest.raises(service.InvalidNodeStatus):
        service.set_status(db, node, status="online", actor=superuser)
    with pytest.raises(service.InvalidNodeStatus):
        service.set_status(db, node, status="whatever", actor=superuser)

    node = service.set_status(db, node, status="offline", actor=superuser, note="解除停用")
    assert node.running_tasks == 0
    node = service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=2)
    assert service.effective_status(node)["status"] == "online"

    events = [event.event_type for event in service.list_events(db, node)]
    assert events.count("status_changed") == 2


def test_draining_node_still_shows_draining_after_heartbeat(db, superuser):
    node, token = _register(db, superuser)
    node = service.set_status(db, node, status="draining", actor=superuser)
    node = service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=1)
    # 心跳证明节点还活着，但排空是人工决定：读时状态必须仍是 draining
    state = service.effective_status(node)
    assert state["status"] == "draining"
    assert state["heartbeat_age_seconds"] is not None
    assert node.status == "draining"


# ---------------------------------------------------------------------------
# 5. 项目隔离与 HTTP
# ---------------------------------------------------------------------------


@pytest.fixture()
def world(db, superuser):
    project_a = factories.make_project(db, superuser)
    project_b = factories.make_project(db, superuser)
    red_a = _user(db, f"red-a-{uuid.uuid4().hex[:6]}", role="redteam")
    red_b = _user(db, f"red-b-{uuid.uuid4().hex[:6]}", role="redteam")
    factories.grant_membership(db, project_a, red_a, "redteam")
    factories.grant_membership(db, project_b, red_b, "redteam")
    node_a, token_a = _register(db, superuser, name="项目A节点", project_id=project_a.id)
    node_platform, token_platform = _register(db, superuser, name="平台节点")
    return {
        "project_a": project_a,
        "project_b": project_b,
        "red_a": red_a,
        "red_b": red_b,
        "node_a": node_a,
        "node_platform": node_platform,
        "token_a": token_a,
        "token_platform": token_platform,
    }


def test_node_visibility_is_project_scoped(client, world):
    a_list = client.get("/api/v1/execution-nodes", headers=factories.auth_headers(world["red_a"]))
    assert a_list.status_code == 200, a_list.text
    refs = {item["node_ref"] for item in a_list.json()["items"]}
    assert world["node_a"].node_ref in refs
    # 平台级节点对所有持有 node.read 的身份可见
    assert world["node_platform"].node_ref in refs

    own = client.get(
        f"/api/v1/execution-nodes/{world['node_a'].node_ref}",
        headers=factories.auth_headers(world["red_a"]),
    )
    assert own.status_code == 200

    cross = client.get(
        f"/api/v1/execution-nodes/{world['node_a'].node_ref}",
        headers=factories.auth_headers(world["red_b"]),
    )
    assert cross.status_code == 404, cross.text

    b_list = client.get("/api/v1/execution-nodes", headers=factories.auth_headers(world["red_b"]))
    b_refs = {item["node_ref"] for item in b_list.json()["items"]}
    assert world["node_a"].node_ref not in b_refs
    assert world["node_platform"].node_ref in b_refs


def test_http_permissions_and_audit(client, db, world, superuser):
    url = "/api/v1/execution-nodes"
    assert client.get(url).status_code == 401

    denied = client.post(
        url,
        json={"name": "红方自建节点", "node_type": "local"},
        headers=factories.auth_headers(world["red_a"]),
    )
    assert denied.status_code == 403, denied.text

    created = client.post(
        url,
        json={
            "name": "远程授权节点",
            "node_type": "remote_agent",
            "host": "10.0.0.9",
            "max_concurrency": 5,
            "capability_tags": ["nmap", "zap"],
        },
        headers=factories.auth_headers(superuser),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["token"].startswith("nodetok_")
    assert "token_hash" not in body
    assert body["status"] == "offline"
    assert body["max_concurrency"] == 5

    node_ref = body["node_ref"]
    token = body["token"]

    no_token = client.post(f"/api/v1/execution-nodes/{node_ref}/heartbeat", json={"running_tasks": 0})
    assert no_token.status_code == 401
    wrong = client.post(
        f"/api/v1/execution-nodes/{node_ref}/heartbeat",
        json={"running_tasks": 0},
        headers={"X-Node-Token": "nodetok_nope"},
    )
    assert wrong.status_code == 401

    beat = client.post(
        f"/api/v1/execution-nodes/{node_ref}/heartbeat",
        json={"running_tasks": 2, "agent_version": "0.1.0", "declared_tools": ["nmap"]},
        headers={"X-Node-Token": token},
    )
    assert beat.status_code == 200, beat.text
    assert beat.json()["status"] == "online"
    assert beat.json()["available_slots"] == 3
    assert "token" not in beat.json()

    listing = client.get(url, headers=factories.auth_headers(superuser))
    assert listing.status_code == 200
    summary = listing.json()["summary"]
    assert summary["total"] >= 3
    assert summary["by_status"]["online"] >= 1

    filtered = client.get(
        f"{url}?status=online", headers=factories.auth_headers(superuser)
    )
    assert filtered.status_code == 200
    assert all(item["status"] == "online" for item in filtered.json()["items"])

    actions = {row.action for row in db.scalars(select(AuditLog)).all()}
    assert "execution_node.register" in actions

    # 轮换令牌：旧令牌失效、新令牌可用、响应只出现一次
    rotated = client.post(
        f"{url}/{node_ref}/rotate-token", headers=factories.auth_headers(superuser)
    )
    assert rotated.status_code == 200, rotated.text
    new_token = rotated.json()["token"]
    assert new_token != token

    old_beat = client.post(
        f"/api/v1/execution-nodes/{node_ref}/heartbeat",
        json={"running_tasks": 0},
        headers={"X-Node-Token": token},
    )
    assert old_beat.status_code == 401
    new_beat = client.post(
        f"/api/v1/execution-nodes/{node_ref}/heartbeat",
        json={"running_tasks": 0},
        headers={"X-Node-Token": new_token},
    )
    assert new_beat.status_code == 200

    events = client.get(f"{url}/{node_ref}/events", headers=factories.auth_headers(superuser))
    assert events.status_code == 200
    kinds = [item["event_type"] for item in events.json()]
    assert "registered" in kinds and "token_rotated" in kinds
    assert new_token not in events.text
    assert "execution_node.rotate_token" in {
        row.action for row in db.scalars(select(AuditLog)).all()
    }


def test_status_endpoint_cannot_set_online(client, world, superuser):
    node_ref = world["node_platform"].node_ref
    res = client.post(
        f"/api/v1/execution-nodes/{node_ref}/status",
        json={"status": "online"},
        headers=factories.auth_headers(superuser),
    )
    assert res.status_code == 422, res.text
    assert "只能由真实心跳" in res.json()["detail"]

    disabled = client.post(
        f"/api/v1/execution-nodes/{node_ref}/status",
        json={"status": "disabled", "note": "pytest 停用"},
        headers=factories.auth_headers(superuser),
    )
    assert disabled.status_code == 200
    assert disabled.json()["status"] == "disabled"

    denied = client.post(
        f"/api/v1/execution-nodes/{node_ref}/status",
        json={"status": "offline"},
        headers=factories.auth_headers(world["red_a"]),
    )
    assert denied.status_code == 403


def test_events_survive_node_row_after_disable_and_reenable(db, superuser):
    node, token = _register(db, superuser)
    service.heartbeat(db, node_ref=node.node_ref, token=token, running_tasks=1)
    service.set_status(db, node, status="disabled", actor=superuser)
    service.set_status(db, node, status="offline", actor=superuser)
    stored = db.scalar(select(ExecutionNodes).where(ExecutionNodes.id == node.id))
    assert stored is not None and stored.status == "offline"
    events = db.scalars(
        select(ExecutionNodeEvents).where(ExecutionNodeEvents.node_pk == node.id)
    ).all()
    assert len(events) >= 4

