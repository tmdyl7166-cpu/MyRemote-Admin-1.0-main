"""TASK-TOOL-001 专项测试：工具能力六阶段生命周期 + 适配器 + 统一输出契约

覆盖：
1. 六阶段生命周期（REGISTERED → INSTALLED / NOT_INSTALLED → ADAPTER_READY / MISSING →
   COMPATIBLE / INCOMPATIBLE → AUTHORIZED / BLOCKED → EXECUTED / FAILED），
   未提供环境 / 目标上下文时阶段 4/5 一律 NOT_EVALUATED（不默认通过）；
2. 第一批安全工具适配器（Nmap / OWASP ZAP / Syft / Grype）：安装检测、参数校验、
   命令构造、输出解析；用 PATH 前置的**假可执行文件**真实跑 subprocess 管线
   （仅证明适配器管线可用，不代表本机装有任何一款真实工具）；
3. 统一输出契约 tool-result/1.0：真实执行器输出 `output["tool_result"]` 可被
   `validate_tool_result` 校验通过，且旧输出键保留；
4. 项目隔离：项目 A 的成员可带 A 的环境/目标查生命周期；非成员查 A 的上下文一律 404；
5. 迁移 0027：种子幂等 + 独立库升/降/再升。

所有断言基于真实数据库（conftest 临时 sqlite）、真实 HTTP（TestClient）与真实子进程。
"""

import json
import os
import shutil
import stat
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from alembic import command
from sqlalchemy import select

from backend.core.config import settings
from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, current_revision, run_migrations, head_revision
from backend.db.models import AttackTools, ProjectMemberships, Roles, TestTools as BuiltinToolRow, Users
from backend.services import tool_adapters, tool_lifecycle, tool_result
from backend.services.tool_adapters import AdapterContext
from backend.services.tool_adapters.nmap import validate_host, validate_port_spec
from backend.tests import factories

STAGE_ORDER = [
    "registration",
    "installation",
    "adaptation",
    "compatibility",
    "authorization",
    "execution",
]

ALLOWED_STATUSES = {
    "registration": {"REGISTERED", "UNREGISTERED"},
    "installation": {"INSTALLED", "NOT_INSTALLED"},
    "adaptation": {"ADAPTER_READY", "MISSING"},
    "compatibility": {"COMPATIBLE", "INCOMPATIBLE", "NOT_EVALUATED"},
    "authorization": {"AUTHORIZED", "BLOCKED", "NOT_EVALUATED"},
    "execution": {"EXECUTED", "FAILED", "NOT_EXECUTED"},
}

NMAP_XML_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<nmaprun scanner="nmap" args="nmap -Pn -n -T3 -sT -p 1-100 -oX - 127.0.0.1" start="1700000000" version="7.95">
<host starttime="1700000000" endtime="1700000001">
<status state="up" reason="user-set"/>
<address addr="127.0.0.1" addrtype="ipv4"/>
<ports>
<port protocol="tcp" portid="80"><state state="open" reason="syn-ack" reason_ttl="64"/><service name="http"/></port>
<port protocol="tcp" portid="443"><state state="closed" reason="reset" reason_ttl="64"/><service name="https"/></port>
</ports>
</host>
</nmaprun>
"""

SYFT_JSON_FIXTURE = {
    "artifacts": [
        {"name": "react", "version": "18.2.0", "type": "npm", "purl": "pkg:npm/react@18.2.0"},
        {"name": "vite", "version": "5.0.0", "type": "npm", "purl": "pkg:npm/vite@5.0.0"},
        {"name": "express", "version": "4.19.2", "type": "npm", "purl": "pkg:npm/express@4.19.2"},
    ],
    "distro": {"name": "debian", "version": "12"},
}

GRYPE_JSON_FIXTURE = {
    "matches": [
        {
            "vulnerability": {
                "id": "CVE-2024-0001",
                "severity": "High",
                "description": "synthetic fixture vulnerability",
                "fix": {"versions": ["4.19.3"], "state": "fixed"},
            },
            "artifact": {"name": "express", "version": "4.19.2", "type": "npm"},
        },
        {
            # 与上一条重复（同漏洞、同包、同版本）→ 必须去重
            "vulnerability": {"id": "CVE-2024-0001", "severity": "High"},
            "artifact": {"name": "express", "version": "4.19.2", "type": "npm"},
        },
        {
            "vulnerability": {"id": "CVE-2024-0002", "severity": "Negligible"},
            "artifact": {"name": "vite", "version": "5.0.0", "type": "npm"},
        },
    ]
}


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str) -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@tool.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=False,
        is_active=True,
        role="observer",
        permissions=[],
        date_joined=_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _grant(db, project, user, role_code: str) -> None:
    role = db.scalar(select(Roles).where(Roles.code == role_code))
    assert role is not None, f"角色种子缺失：{role_code}"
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


def _stage_map(payload):
    return {stage["stage"]: stage for stage in payload["stages"]}


def _write_executable(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    try:
        path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:  # pragma: no cover - Windows 上无独立执行位
        pass


def _make_fake_nmap(tmp_path: Path) -> Path:
    """生成假 nmap 可执行文件（仅测试适配器管线；不是真实 Nmap）。"""
    fake_dir = tmp_path / "fake-bin"
    fake_dir.mkdir(parents=True, exist_ok=True)
    (fake_dir / "fixture.xml").write_bytes(NMAP_XML_FIXTURE)
    cmd = (
        "@echo off\r\n"
        'if "%~1"=="--version" goto version\r\n'
        'type "%~dp0fixture.xml"\r\n'
        "exit /b 0\r\n"
        ":version\r\n"
        "echo Nmap version 7.95 fake fixture\r\n"
        "exit /b 0\r\n"
    )
    (fake_dir / "nmap.cmd").write_bytes(cmd.encode("utf-8"))
    sh = (
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "Nmap version 7.95 fake fixture"; exit 0; fi\n'
        'exec cat "$(dirname "$0")/fixture.xml"\n'
    )
    _write_executable(fake_dir / "nmap", sh)
    return fake_dir


def _prepend_path(monkeypatch, directory: Path) -> None:
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{os.environ.get('PATH', '')}")
    tool_lifecycle.clear_install_cache()


@pytest.fixture()
def world(db, superuser):
    """项目 A（含已验证环境 + 回环目标）与三个成员（红/蓝/观察），以及一个非成员。"""
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser)
    member_red = _user(db, f"red-{uuid.uuid4().hex[:6]}")
    member_blue = _user(db, f"blue-{uuid.uuid4().hex[:6]}")
    member_obs = _user(db, f"obs-{uuid.uuid4().hex[:6]}")
    outsider = _user(db, f"out-{uuid.uuid4().hex[:6]}")
    _grant(db, project, member_red, "redteam")
    _grant(db, project, member_blue, "blueteam")
    _grant(db, project, member_obs, "observer")
    return {
        "project": project,
        "env": env,
        "target": target,
        "red": member_red,
        "blue": member_blue,
        "obs": member_obs,
        "outsider": outsider,
    }


# ---------------------------------------------------------------------------
# 1. 注册表 / 迁移
# ---------------------------------------------------------------------------


def test_adapter_registry_has_first_batch_tools():
    # 0027 第一批：nmap / zaproxy / syft / grype；0033 第二批内置：http/dns/tls/host_audit
    # 0035（EXECUTION-004）新增受控子进程探针适配器 proc_probe（可信命令白名单，不是任意命令执行）
    expected = {"nmap", "zaproxy", "syft", "grype", "http_probe", "dns_probe", "tls_probe", "host_audit", "proc_probe"}
    assert set(tool_adapters.adapter_keys()) == expected
    for adapter in tool_adapters.list_adapters():
        assert adapter.adapter_version
        assert adapter.limitations, f"{adapter.tool_key} 必须声明能力边界"
    assert tool_adapters.get_adapter("nmap").requires_target is True
    assert tool_adapters.get_adapter("syft").requires_target is False
    assert tool_adapters.get_adapter("does-not-exist") is None


def test_migration_0027_seeded_syft_and_grype_in_ledger(db):
    rows = {
        row.tool_key: row
        for row in db.scalars(select(AttackTools).where(AttackTools.tool_key.in_(["syft", "grype"]))).all()
    }
    assert set(rows) == {"syft", "grype"}
    for key, row in rows.items():
        assert row.group_key == "sca"
        assert row.status in {"installed", "not_installed"}
        assert row.binary_candidates == [key]
        assert row.plain_purpose and row.plain_results
    nmap = db.scalar(select(AttackTools).where(AttackTools.tool_key == "nmap"))
    zap = db.scalar(select(AttackTools).where(AttackTools.tool_key == "zaproxy"))
    assert nmap is not None and zap is not None


def test_migration_0027_roundtrip_on_isolated_database(tmp_path):
    db_path = tmp_path / "tool0027.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == head_revision()

    import sqlite3

    con = sqlite3.connect(db_path)
    try:
        # 0027 补登 syft/grype 后基准 34；0033 再补 4 个内置适配器工具 → 38；
        # 0035（EXECUTION-004）种下受控子进程探针 proc_probe → 39
        assert con.execute("SELECT COUNT(*) FROM attack_tools").fetchone()[0] == 39
        assert con.execute("SELECT COUNT(*) FROM attack_tools WHERE tool_key IN ('syft','grype')").fetchone()[0] == 2
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, "0026_project_source_profiles")
    assert current_revision(url) == "0026_project_source_profiles"
    con = sqlite3.connect(db_path)
    try:
        assert con.execute("SELECT COUNT(*) FROM attack_tools").fetchone()[0] == 32
        assert con.execute("SELECT COUNT(*) FROM attack_tools WHERE tool_key IN ('syft','grype')").fetchone()[0] == 0
    finally:
        con.close()

    assert run_migrations(url, backup=False) == head_revision()
    assert run_migrations(url, backup=False) == head_revision()  # 幂等重放


# ---------------------------------------------------------------------------
# 2. 统一输出契约
# ---------------------------------------------------------------------------


def test_tool_result_contract_helpers():
    assert tool_result.validate_tool_result(tool_result.build_tool_result(tool_key="nmap", status="executed", summary="ok")) == []
    check_style = tool_result.normalize_finding({"name": "hsts_header", "passed": False, "detail": "缺少 HSTS"})
    assert check_style["kind"] == "check" and check_style["severity"] == "low" and check_style["passed"] is False
    str_style = tool_result.normalize_finding("plain note")
    assert str_style["kind"] == "note" and str_style["severity"] == "info"
    assert tool_result.extract_metrics({"status_code": 200, "ok": True, "elapsed_ms": 12}) == {
        "status_code": 200,
        "elapsed_ms": 12,
    }
    bad = {"contract_version": "x", "tool_key": "k", "status": "weird", "summary": "s", "findings": [{"kind": "a"}],
           "metrics": {}, "evidence": [], "limitations": [], "started_at": None, "finished_at": None}
    problems = tool_result.validate_tool_result(bad)
    assert any("status 非法" in p for p in problems)
    assert any("severity" in p for p in problems)


# ---------------------------------------------------------------------------
# 3. 生命周期 API
# ---------------------------------------------------------------------------


def test_lifecycle_list_endpoint_covers_all_tools_and_six_stages(client, superuser, db):
    res = client.get("/api/v1/tools/lifecycle", headers=factories.auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    attack_count = len(db.scalars(select(AttackTools)).all())
    builtin_count = len(db.scalars(select(BuiltinToolRow)).all())
    assert body["total"] == attack_count + builtin_count
    assert body["counts"]["total"] == body["total"]
    assert body["counts"]["external"] == attack_count
    assert body["counts"]["builtin"] == builtin_count

    items = {item["tool_key"]: item for item in body["items"]}
    assert "nmap" in items and "zaproxy" in items and "syft" in items and "grype" in items
    assert "web_security_runner" in items

    for item in body["items"]:
        assert [s["stage"] for s in item["stages"]] == STAGE_ORDER
        assert item["ready_for_execution"] is False  # 未带上下文 → 阶段 4/5 NOT_EVALUATED
        for s in item["stages"]:
            assert s["status"] in ALLOWED_STATUSES[s["stage"]], (item["tool_key"], s)
        stages = _stage_map(item)
        assert stages["registration"]["status"] == "REGISTERED"
        assert stages["compatibility"]["status"] == "NOT_EVALUATED"
        assert stages["authorization"]["status"] == "NOT_EVALUATED"
        assert stages["execution"]["status"] in {"EXECUTED", "FAILED", "NOT_EXECUTED"}
        assert stages["installation"]["status"] in {"INSTALLED", "NOT_INSTALLED"}

    assert items["nmap"]["source"] == "external"
    assert _stage_map(items["nmap"])["adaptation"]["status"] == "ADAPTER_READY"
    assert items["web_security_runner"]["source"] == "builtin"
    assert _stage_map(items["web_security_runner"])["adaptation"]["status"] == "ADAPTER_READY"
    assert _stage_map(items["web_security_runner"])["installation"]["status"] == "INSTALLED"


def test_lifecycle_unknown_tool_is_404_and_requires_login(client, superuser):
    assert client.get("/api/v1/tools/lifecycle/not_a_real_tool", headers=factories.auth_headers(superuser)).status_code == 404
    assert client.get("/api/v1/tools/lifecycle").status_code == 401


def test_lifecycle_nmap_installation_stage_matches_host_reality(client, superuser):
    """生命周期不能凭空说"已安装"：必须与本机真实 shutil.which 结果一致。"""
    tool_lifecycle.clear_install_cache()
    expected = "INSTALLED" if shutil.which("nmap") else "NOT_INSTALLED"
    res = client.get("/api/v1/tools/lifecycle/nmap", headers=factories.auth_headers(superuser))
    assert res.status_code == 200, res.text
    stage = _stage_map(res.json())["installation"]
    assert stage["status"] == expected
    if expected == "NOT_INSTALLED":
        assert stage["evidence"]["detected_path"] is None


def test_lifecycle_context_evaluates_compatibility_and_authorization(client, superuser, world):
    res = client.get(
        "/api/v1/tools/lifecycle/nmap",
        params={"environment_id": world["env"].id, "target_id": world["target"].target_id},
        headers=factories.auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    stages = _stage_map(body)
    assert stages["compatibility"]["status"] == "COMPATIBLE"
    assert stages["authorization"]["status"] == "AUTHORIZED"
    assert body["context"]["environment_id"] == world["env"].environment_id
    assert body["context"]["target_id"] == world["target"].target_id

    # 观察方成员（有 project.read，无 environment.read）也可用项目读取权限查询
    res_obs = client.get(
        "/api/v1/tools/lifecycle/nmap",
        params={"environment_id": world["env"].id},
        headers=factories.auth_headers(world["obs"]),
    )
    assert res_obs.status_code == 200, res_obs.text
    obs_stages = _stage_map(res_obs.json())
    # 只带环境不带目标：nmap 需要目标 → 环境检测不通过
    assert obs_stages["compatibility"]["status"] == "INCOMPATIBLE"
    assert "target" in obs_stages["compatibility"]["detail"].lower() or "目标" in obs_stages["compatibility"]["detail"]


def test_lifecycle_unverified_env_is_incompatible_and_expired_auth_is_blocked(client, superuser, db):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser, verified=False, authorization_status="pending")
    target = factories.make_target(db, env, superuser)
    res = client.get(
        "/api/v1/tools/lifecycle/nmap",
        params={"environment_id": env.id, "target_id": target.target_id},
        headers=factories.auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    stages = _stage_map(res.json())
    assert stages["compatibility"]["status"] == "INCOMPATIBLE"
    assert "隔离" in stages["compatibility"]["detail"]
    assert stages["authorization"]["status"] == "BLOCKED"
    assert "授权" in stages["authorization"]["detail"]


def test_lifecycle_project_isolation_blocks_outsiders(client, world):
    url = "/api/v1/tools/lifecycle/nmap"
    params = {"environment_id": world["env"].id, "target_id": world["target"].target_id}
    # 非成员：查 A 的环境 / 目标 → 404（不泄露对象是否存在）
    assert client.get(url, params=params, headers=factories.auth_headers(world["outsider"])).status_code == 404
    assert client.get(url, params={"environment_id": world["env"].id}, headers=factories.auth_headers(world["outsider"])).status_code == 404
    assert client.get(url, params={"target_id": world["target"].target_id}, headers=factories.auth_headers(world["outsider"])).status_code == 404
    # A 的成员：可以（红/蓝/观察均持 project.read）
    for person in ("red", "blue", "obs"):
        res = client.get(url, params=params, headers=factories.auth_headers(world[person]))
        assert res.status_code == 200, (person, res.text)


def test_lifecycle_fake_nmap_binary_passes_all_gates(client, superuser, world, monkeypatch, tmp_path):
    """用假 nmap 可执行文件（PATH 前置）验证：安装检测 → 适配 → 兼容 → 授权 → ready。"""
    fake_dir = _make_fake_nmap(tmp_path)
    _prepend_path(monkeypatch, fake_dir)
    try:
        res = client.get(
            "/api/v1/tools/lifecycle/nmap",
            params={"environment_id": world["env"].id, "target_id": world["target"].target_id},
            headers=factories.auth_headers(superuser),
        )
        assert res.status_code == 200, res.text
        body = res.json()
        stages = _stage_map(body)
        assert stages["installation"]["status"] == "INSTALLED"
        assert "7.95" in (stages["installation"]["evidence"]["detected_version"] or "")
        assert stages["adaptation"]["status"] == "ADAPTER_READY"
        assert stages["compatibility"]["status"] == "COMPATIBLE"
        assert stages["authorization"]["status"] == "AUTHORIZED"
        assert body["ready_for_execution"] is True
        assert body["blocked_at"] is None
        assert stages["execution"]["status"] == "NOT_EXECUTED"
    finally:
        tool_lifecycle.clear_install_cache()


# ---------------------------------------------------------------------------
# 4. 适配器：参数校验 / 命令构造 / 解析 / 假二进制真跑
# ---------------------------------------------------------------------------


def test_nmap_port_and_host_validation():
    assert validate_port_spec(None) == "1-100"
    assert validate_port_spec("22,80,443") == "22,80,443"
    assert validate_port_spec("8000-8010") == "8000-8010"
    for bad in ("0", "65536", "80;rm -rf /", "abc", "1-", "-5", "1,,2", "1-100,200-300"):
        with pytest.raises(ValueError):
            validate_port_spec(bad)
    assert validate_host("127.0.0.1") == "127.0.0.1"
    assert validate_host("::1") == "::1"
    for bad in ("", "-oX", "a b", "http://x", "a;b", "-sV"):
        with pytest.raises(ValueError):
            validate_host(bad)


def test_nmap_adapter_command_and_parse():
    adapter = tool_adapters.get_adapter("nmap")

    class _T:
        address = "127.0.0.1"
        target_type = "web_service"
        protocol = "http"
        port = 8000
        path = None
        enabled = True

    ctx = AdapterContext(target=_T(), ports="80,443", timeout_seconds=20)
    cmd = adapter.build_command(ctx, "/usr/bin/nmap")
    assert cmd[0] == "/usr/bin/nmap"
    assert "-sT" in cmd and "-Pn" in cmd and "-n" in cmd
    assert cmd[-1] == "127.0.0.1"
    assert cmd[cmd.index("-p") + 1] == "80,443"
    assert "--script" not in cmd and "-sV" not in cmd

    proc = {"ok": True, "returncode": 0, "stdout": NMAP_XML_FIXTURE, "stderr": b"", "timed_out": False, "truncated": False, "elapsed_ms": 15, "error": None}
    outcome = adapter.parse_output(proc, ctx)
    assert outcome.status == "executed"
    assert outcome.metrics["ports_scanned"] == 2
    assert outcome.metrics["open_ports"] == 1
    assert outcome.findings[0]["kind"] == "open_port"
    assert outcome.findings[0]["port"] == 80
    assert outcome.evidence[0]["data_type"] == "nmap_xml"


def test_nmap_adapter_fake_binary_full_pipeline(db, world, monkeypatch, tmp_path):
    fake_dir = _make_fake_nmap(tmp_path)
    _prepend_path(monkeypatch, fake_dir)

    adapter = tool_adapters.get_adapter("nmap")
    install = adapter.detect_installation()
    assert install["status"] == "installed"
    assert "7.95" in install["version"]

    ctx = AdapterContext(
        environment=world["env"],
        target=world["target"],
        project=world["project"],
        ports="1-100",
        timeout_seconds=20,
    )
    outcome = adapter.run(ctx)
    assert outcome.status == "executed", outcome.error
    assert outcome.metrics["open_ports"] == 1
    assert outcome.tool_version is not None
    assert outcome.command and outcome.command[-1] == "127.0.0.1"

    result = tool_result.build_tool_result(
        tool_key="nmap",
        tool_version=outcome.tool_version,
        adapter_version=adapter.adapter_version,
        status=outcome.status,
        summary=outcome.summary,
        findings=outcome.findings,
        metrics=outcome.metrics,
        evidence=[{"evidence_id": "EV-TEST", "data_type": outcome.evidence[0]["data_type"], "file_hash": "x", "hash_verification_status": "verified"}],
        limitations=outcome.limitations,
        started_at=_now(),
        finished_at=_now(),
        error=outcome.error,
    )
    assert tool_result.validate_tool_result(result) == []
    tool_lifecycle.clear_install_cache()


def test_syft_adapter_parse_and_compatibility(tmp_path):
    adapter = tool_adapters.get_adapter("syft")
    # 目录不存在 → 不兼容
    bad = adapter.compatibility(AdapterContext(repo_path=str(tmp_path / "nope")))
    assert bad.ok is False and "源码目录不可用" in bad.reasons[0]
    # 真实临时目录 → 兼容
    ok = adapter.compatibility(AdapterContext(repo_path=str(tmp_path)))
    assert ok.ok is True

    proc = {
        "ok": True,
        "returncode": 0,
        "stdout": json.dumps(SYFT_JSON_FIXTURE).encode("utf-8"),
        "stderr": b"",
        "timed_out": False,
        "truncated": False,
        "elapsed_ms": 30,
        "error": None,
    }
    outcome = adapter.parse_output(proc, AdapterContext(repo_path=str(tmp_path)))
    assert outcome.status == "executed"
    assert outcome.metrics["artifacts"] == 3
    assert outcome.metrics["artifact_types"] == {"npm": 3}
    assert len(outcome.findings) == 3
    assert outcome.findings[0]["kind"] == "sbom_package"
    assert outcome.evidence[0]["data_type"] == "syft_sbom"


def test_grype_adapter_parse_dedupe_and_sbom_validation(tmp_path):
    adapter = tool_adapters.get_adapter("grype")
    assert adapter.compatibility(AdapterContext()).ok is False  # 无 SBOM
    sbom = tmp_path / "sbom.json"
    sbom.write_text(json.dumps(SYFT_JSON_FIXTURE), encoding="utf-8")
    assert adapter.compatibility(AdapterContext(sbom_path=str(sbom))).ok is True
    bad = tmp_path / "sbom.txt"
    bad.write_text("x", encoding="utf-8")
    assert adapter.compatibility(AdapterContext(sbom_path=str(bad))).ok is False

    proc = {
        "ok": True,
        "returncode": 0,
        "stdout": json.dumps(GRYPE_JSON_FIXTURE).encode("utf-8"),
        "stderr": b"",
        "timed_out": False,
        "truncated": False,
        "elapsed_ms": 25,
        "error": None,
    }
    outcome = adapter.parse_output(proc, AdapterContext(sbom_path=str(sbom)))
    assert outcome.status == "executed"
    assert outcome.metrics["matches"] == 3
    assert outcome.metrics["unique_vulnerabilities"] == 2  # 去重
    assert outcome.metrics["by_severity"]["high"] == 1
    assert outcome.metrics["by_severity"]["low"] == 1  # Negligible → low
    assert outcome.findings[0]["fixed_versions"] == ["4.19.3"]
    assert outcome.evidence[0]["data_type"] == "grype_vulnerabilities"


def test_zap_adapter_parse_alerts_and_requires_config(monkeypatch):
    adapter = tool_adapters.get_adapter("zaproxy")
    monkeypatch.setattr(settings, "ZAP_API_BASE_URL", "", raising=False)
    compat = adapter.compatibility(AdapterContext())
    assert compat.ok is False
    assert any("ZAP_API_BASE_URL" in r for r in compat.reasons)

    alerts = [
        {"name": "Missing Anti-clickjacking Header", "risk": "Medium", "url": "http://127.0.0.1:8000/", "confidence": "Medium", "pluginId": "10020"},
        {"name": "X-Content-Type-Options Header Missing", "risk": "Low", "url": "http://127.0.0.1:8000/", "confidence": "Medium", "pluginId": "10021"},
        {"name": "Information Disclosure", "risk": "Informational", "url": "http://127.0.0.1:8000/", "confidence": "Low", "pluginId": "10023"},
    ]
    findings = adapter.parse_alerts(alerts)
    assert [f["severity"] for f in findings] == ["medium", "low", "info"]
    assert all(f["kind"] == "zap_alert" for f in findings)


class _ZapStubHandler(BaseHTTPRequestHandler):
    """本地回环 ZAP API 桩（只实现本适配器会调用的 4 个只读/抓取端点）。"""

    calls: list = []

    def log_message(self, format, *args):  # noqa: A002
        return

    def _json(self, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        self.__class__.calls.append(("GET", path))
        if path == "/JSON/version/":
            self._json({"version": "2.15.0-stub"})
        elif path == "/JSON/spider/view/status/":
            self._json({"status": "100"})
        elif path == "/JSON/alert/view/alerts/":
            self._json({"alerts": [{"name": "Stub Alert", "risk": "High", "url": "http://127.0.0.1/", "description": "stub"}]})
        else:
            self._json({"code": "not_found"})

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        self.__class__.calls.append(("POST", parsed.path, qs.get("url", [""])[0]))
        if parsed.path == "/JSON/spider/action/start/":
            self._json({"scan": "1"})
        else:
            self._json({"code": "not_found"})


def test_zap_adapter_run_against_local_stub(monkeypatch, db, superuser):
    project = factories.make_project(db, superuser)
    env = factories.make_environment(db, project, superuser)
    target = factories.make_target(db, env, superuser)
    _ZapStubHandler.calls.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ZapStubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(settings, "ZAP_API_BASE_URL", f"http://127.0.0.1:{port}", raising=False)
    monkeypatch.setattr(settings, "ZAP_API_KEY", "stub-key", raising=False)
    try:
        adapter = tool_adapters.get_adapter("zaproxy")
        ctx = AdapterContext(environment=env, target=target, project=project, timeout_seconds=10)
        outcome = adapter.run(ctx)
        assert outcome.status == "executed", outcome.error
        assert outcome.metrics["alerts"] == 1
        assert outcome.findings[0]["severity"] == "high"
        assert outcome.tool_version == "2.15.0-stub"
        paths = [c[1] for c in _ZapStubHandler.calls]
        assert "/JSON/version/" in paths
        assert "/JSON/spider/action/start/" in paths
        assert "/JSON/alerts/view/alerts/" not in paths  # 没调用不存在的路径
        assert "/JSON/alert/view/alerts/" in paths
        # 凭据不回显在结果里
        assert "stub-key" not in json.dumps(outcome.metrics)
        assert all("stub-key" not in str(e.get("source", "")) for e in outcome.evidence)
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# 5. 真实执行器输出统一契约 + 执行阶段回填
# ---------------------------------------------------------------------------


def _create_project(client, headers):
    code = f"TOOL-{uuid.uuid4().hex[:8].upper()}"
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"TOOL 项目 {code}",
            "campaign_id": code,
            "scope": {
                "targets": ["127.0.0.1"],
                "authorization": {
                    "status": "authorized",
                    "authorized_by": "pytest",
                    "reference": f"AUTH-{code}",
                    "expires_at": "2099-12-31",
                },
            },
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_executor_output_has_unified_tool_result_and_lifecycle_execution_stage(client, superuser, http_target):
    admin = factories.auth_headers(superuser)
    project = _create_project(client, admin)
    env_resp = client.post(
        "/api/v1/environments",
        json={
            "name": "TOOL 隔离环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "TOOL-ENV-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=admin,
    )
    assert env_resp.status_code == 201, env_resp.text
    env = env_resp.json()
    target_resp = client.post(
        f"/api/v1/environments/{env['id']}/targets",
        json={
            "name": "TOOL 本地目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=admin,
    )
    assert target_resp.status_code == 201, target_resp.text
    target = target_resp.json()
    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert checked.status_code == 200, checked.text

    created = client.post(
        "/api/v1/tasks",
        json={
            "name": "TOOL 统一契约验证任务",
            "description": "验证 execution.output.tool_result",
            "campaign_id": project["id"],
            "environment_id": env["id"],
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": target["target_id"],
            "priority": 5,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    ref = created.json()["id"]
    assert client.post(f"/api/v1/tasks/{ref}/submit", json={"comment": "提交"}, headers=admin).status_code == 200
    assert client.post(f"/api/v1/tasks/{ref}/approve", json={"comment": "同意"}, headers=admin).status_code == 200
    executed = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert executed.status_code == 200, executed.text
    execution = executed.json()["execution"]
    assert execution["status"] == "executed", execution.get("error")

    output = execution["output"]
    # 旧键保留
    assert output["runner_key"] == "web_security_runner"
    assert isinstance(output["findings"], list) and output["findings"]
    # 新键：统一契约
    tr = output["tool_result"]
    assert tool_result.validate_tool_result(tr) == []
    assert tr["contract_version"] == "tool-result/1.0"
    assert tr["tool_key"] == "web_security_runner"
    assert tr["status"] == "executed"
    assert tr["started_at"] and tr["finished_at"]
    assert tr["findings"] and tr["findings"][0]["kind"] == "check"
    assert tr["findings"][0]["severity"] in {"info", "low"}
    assert tr["metrics"]["status_code"] == 200
    assert len(tr["evidence"]) >= 1
    assert tr["evidence"][0]["hash_verification_status"] == "verified"
    assert tr["limitations"]

    # 生命周期「真实执行」阶段应反映这次真实执行
    life = client.get("/api/v1/tools/lifecycle/web_security_runner", headers=admin)
    assert life.status_code == 200, life.text
    stages = _stage_map(life.json())
    assert stages["execution"]["status"] == "EXECUTED"
    assert stages["execution"]["evidence"]["execution_id"] == execution["execution_id"]
    # 带环境/目标上下文时内置 Runner 也应判定为可执行
    life_ctx = client.get(
        "/api/v1/tools/lifecycle/web_security_runner",
        params={"environment_id": env["id"], "target_id": target["target_id"]},
        headers=admin,
    )
    assert life_ctx.status_code == 200, life_ctx.text
    ctx_stages = _stage_map(life_ctx.json())
    assert ctx_stages["compatibility"]["status"] == "COMPATIBLE", ctx_stages["compatibility"]
    assert ctx_stages["authorization"]["status"] == "AUTHORIZED", ctx_stages["authorization"]
    assert life_ctx.json()["ready_for_execution"] is True
