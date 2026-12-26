"""TASK-TOOL-002 专项测试：工具健康检查历史（迁移 0029 + /tools/health-checks）

覆盖：
1. 迁移 0029 独立库升 / 降 / 再升，表与索引真实存在；
2. 单工具检查落库：缺失工具 → `NOT_INSTALLED` + `ready=False` + 真实 `blocked_at`；
3. 版本变化：先假 7.95 再假 7.96（PATH 前置假可执行文件，真实 subprocess 探测），
   第二次记录的 `changes.version_changed` 必须如实反映 7.95 → 7.96；
4. 全量检查覆盖 `/tools/lifecycle` 中的每一个工具（同源，不维护第二份清单）；
5. 权限与审计：`tool.manage` 才可触发（红方 403）、`tool.read` 可读、未登录 401，
   触发写 `audit_log(action='tool.health_check')`；
6. 汇总只基于真实记录：未安装工具进 `missing`，`last_checked_at` 来自最新一条。

所有断言基于 conftest 临时 sqlite、真实 HTTP（TestClient）与真实子进程探测。
"""

import os
import sqlite3
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select, text

from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, head_revision, run_migrations
from backend.db.models import AuditLog, ProjectMemberships, Roles, ToolHealthChecks, Users
from backend.services import tool_health, tool_lifecycle
from backend.tests import factories

HEAD = head_revision()
PREVIOUS = "0028_findings_and_events"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, role: str = "observer") -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@health.test",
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


def _write_fake_nmap(directory: Path, version: str) -> None:
    """可切换版本的假 nmap：只服务版本探测，不参与真实扫描。"""
    directory.mkdir(parents=True, exist_ok=True)
    cmd = (
        "@echo off\r\n"
        'if "%~1"=="--version" goto version\r\n'
        "exit /b 9\r\n"
        ":version\r\n"
        f"echo Nmap version {version} fake fixture\r\n"
        "exit /b 0\r\n"
    )
    (directory / "nmap.cmd").write_bytes(cmd.encode("utf-8"))
    sh = (
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then echo "Nmap version {version} fake fixture"; exit 0; fi\n'
        "exit 9\n"
    )
    script = directory / "nmap"
    script.write_text(sh, encoding="utf-8")
    try:
        script.chmod(script.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:  # pragma: no cover - Windows 无独立执行位
        pass


def _prepend(monkeypatch, directory: Path) -> None:
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{os.environ.get('PATH', '')}")
    tool_lifecycle.clear_install_cache()


# ---------------------------------------------------------------------------
# 1. 迁移
# ---------------------------------------------------------------------------


def test_migration_0029_roundtrip_on_isolated_database(tmp_path):
    db_path = tmp_path / "tool0029.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == HEAD

    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "tool_health_checks" in tables
        cols = {row[1] for row in con.execute("PRAGMA table_info(tool_health_checks)")}
        assert {
            "check_ref", "tool_key", "tool_source", "check_type", "installation_status",
            "version", "path", "probe_command", "adapter_status", "compatible", "ready",
            "blocked_at", "detail", "changes", "duration_ms", "actor_id", "actor_name", "created_at",
        } <= cols
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {
            "ix_tool_health_checks_tool_key",
            "ix_tool_health_checks_created_at",
            "ix_tool_health_checks_tool_created",
        } <= indexes
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "tool_health_checks" not in tables
        # 降级不能带走发现项（只删自己建的表）
        assert {"findings", "finding_events"} <= tables
    finally:
        con.close()

    assert run_migrations(url, backup=False) == HEAD


# ---------------------------------------------------------------------------
# 2. 单工具真实探测（本机没装 nmap 的诚实结果）
# ---------------------------------------------------------------------------


def test_check_missing_tool_is_recorded_honestly(db, superuser):
    row = tool_health.run_health_check(db, "nmap", actor=superuser, check_type="api")
    assert row.check_ref.startswith("HC-")
    assert row.tool_key == "nmap"
    assert row.installation_status == "NOT_INSTALLED"
    assert row.version is None
    assert row.ready is False
    assert row.blocked_at == "installation"
    assert row.duration_ms is not None and row.duration_ms >= 0
    assert row.actor_name == superuser.username
    assert row.detail  # 必须有一句人读原因，不能空着

    stored = db.scalar(select(ToolHealthChecks).where(ToolHealthChecks.check_ref == row.check_ref))
    assert stored is not None


def test_check_unknown_tool_raises(db):
    with pytest.raises(tool_health.UnknownTool):
        tool_health.run_health_check(db, "no-such-tool")


def test_version_change_is_diffed_across_checks(db, monkeypatch, tmp_path):
    fake_dir = tmp_path / "fake-bin"
    _write_fake_nmap(fake_dir, "7.95")
    _prepend(monkeypatch, fake_dir)

    first = tool_health.run_health_check(db, "nmap")
    assert first.installation_status == "INSTALLED"
    assert first.version and "7.95" in first.version

    _write_fake_nmap(fake_dir, "7.96")
    tool_lifecycle.clear_install_cache()
    second = tool_health.run_health_check(db, "nmap")
    assert second.installation_status == "INSTALLED"
    assert "7.96" in (second.version or "")
    change = (second.changes or {}).get("version_changed")
    assert change, f"版本变化必须落在 changes 里：{second.changes}"
    assert "7.95" in (change["from"] or "")
    assert "7.96" in (change["to"] or "")
    assert "版本变化" in (second.detail or "")

    history = tool_health.list_checks(db, tool_key="nmap")
    assert len(history) >= 2
    assert history[0].check_ref == second.check_ref  # 倒序，最新在前
    assert history[1].check_ref == first.check_ref


# ---------------------------------------------------------------------------
# 3. 全量检查与工具清单同源
# ---------------------------------------------------------------------------


def test_run_all_covers_every_lifecycle_tool(db, superuser):
    expected = [item["tool_key"] for item in tool_lifecycle.list_lifecycles(db)["items"]]
    assert len(expected) >= 30
    rows = tool_health.run_all(db, actor=superuser, check_type="scheduled")
    assert [row.tool_key for row in rows] == expected
    assert all(row.check_type == "scheduled" for row in rows)
    stored = {row.tool_key for row in tool_health.list_checks(db, limit=500)}
    assert set(expected) <= stored

    summary = tool_health.summarize(db)
    assert summary["tools_checked"] == len(set(expected))
    assert summary["checks_total"] >= len(rows)
    assert summary["last_checked_at"]
    # 本机没装 nmap → 必须出现在 missing 里，而不是被算作"没问题"
    assert "nmap" in summary["missing"]


# ---------------------------------------------------------------------------
# 4. HTTP：权限 / 审计 / 读取
# ---------------------------------------------------------------------------


@pytest.fixture()
def world(db, superuser):
    project = factories.make_project(db, superuser)
    red = _user(db, f"red-{uuid.uuid4().hex[:6]}", role="redteam")
    _grant(db, project, red, "redteam")
    return {"project": project, "red": red}


def test_health_check_endpoint_requires_manage_permission(client, world, superuser):
    url = "/api/v1/tools/health-checks"
    assert client.get(url).status_code == 401

    denied = client.post(
        url, json={"tool_key": "nmap"}, headers=factories.auth_headers(world["red"])
    )
    assert denied.status_code == 403, denied.text

    ok = client.post(url, json={"tool_key": "nmap"}, headers=factories.auth_headers(superuser))
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["total"] == 1
    check = body["checks"][0]
    assert check["tool_key"] == "nmap"
    assert check["ready"] is False
    assert check["detail"]

    listing = client.get(
        url, params={"tool_key": "nmap"}, headers=factories.auth_headers(world["red"])
    )
    assert listing.status_code == 200, listing.text
    payload = listing.json()
    assert payload["total"] >= 1
    assert "nmap" in payload["latest"]
    assert payload["summary"]["tools_checked"] >= 1

    unknown = client.post(
        url, json={"tool_key": "not-registered"}, headers=factories.auth_headers(superuser)
    )
    assert unknown.status_code == 404


def test_health_check_writes_audit(client, db, superuser):
    res = client.post(
        "/api/v1/tools/health-checks",
        json={"tool_key": "nmap", "check_type": "manual"},
        headers=factories.auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    check_ref = res.json()["checks"][0]["check_ref"]

    actions = [
        row.action
        for row in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc())).all()
    ]
    assert "tool.health_check" in actions
    row = db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "tool.health_check")
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    assert row.after_json and check_ref in row.after_json.get("checks", [])

    # 落库与响应一致
    stored = db.execute(
        text("SELECT tool_key, check_type FROM tool_health_checks WHERE check_ref = :ref"),
        {"ref": check_ref},
    ).fetchone()
    assert stored == ("nmap", "manual")

