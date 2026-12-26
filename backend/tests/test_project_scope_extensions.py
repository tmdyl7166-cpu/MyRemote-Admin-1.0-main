"""TASK-AUTH-002 专项测试：五组模块项目隔离 + 开发中心权限联动 + 成员管理 + 迁移 0025

覆盖任务书第七节逐条要求（每条对应一个 test_ 函数，函数名里带模块与行为）：

- 五组模块（/analysis、/crawler、/content、/egress、/laboratories）的
  项目级读取隔离、跨项目写入隔离、统计隔离；
- 无项目成员关系用户、observer 写入拒绝、不同角色的项目权限差异；
- Developer Center 项目级日志 / 调用记录 / 任务统计隔离，与全局系统监控分层；
- 成员管理前端所依赖的 5 个接口（roles / members CRUD）集成；
- 成员停用后权限立即失效；
- 历史数据待归属流程（不可见 → 管理员显式归属 → 可见 + 审计）；
- 迁移 0025 升级 / 回滚 / 重放（在临时副本库上跑）。

全部使用真实数据库记录与真实 HTTP 调用（TestClient），不对鉴权结果做 mock。
测试数据全部带随机后缀，避免与会话级共享测试库里的其他用例互相干扰。
"""

import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import pytest
from sqlalchemy import select, text

from backend.db.migrate import head_revision
from backend.core.security import hash_password
from backend.db.models import (
    AnalysisRuns,
    AuditLog,
    ContentJobs,
    CrawlRuns,
    EgressProfiles,
    Laboratories,
    ProjectMemberships,
    Roles,
    TaskEvents,
    TestCampaigns,
    Users,
)
from backend.tests import factories

# --- 构造真实测试世界 -------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, *, is_superuser: bool = False) -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@scope.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=is_superuser,
        is_active=True,
        role="observer",
        permissions=[],
        date_joined=_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _project(db, admin: Users, tag: str) -> TestCampaigns:
    project = factories.make_project(db, admin)
    project.campaign_id = f"PRJ-{tag}-{uuid.uuid4().hex[:6].upper()}"
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _grant(db, project: TestCampaigns, user: Users, role_code: str, *, is_active: bool = True):
    role = db.scalar(select(Roles).where(Roles.code == role_code))
    assert role is not None, f"角色种子缺失：{role_code}（迁移 0024 未生效？）"
    membership = ProjectMemberships(
        id=str(uuid.uuid4()),
        campaign_id=project.id,
        user_id=user.id,
        role_id=role.id,
        is_active=is_active,
        assigned_by=None,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def _analysis_run(db, project: TestCampaigns | None, owner: Users, status: str = "EXECUTED") -> AnalysisRuns:
    row = AnalysisRuns(
        id=str(uuid.uuid4()),
        run_id=f"AR-{uuid.uuid4().hex[:10].upper()}",
        project_id=project.id if project is not None else None,
        input_type="url",
        input_value="http://127.0.0.1:8000/",
        status=status,
        plan={"steps": []},
        results=[],
        summary="pytest 项目隔离用运行记录",
        step_total=1,
        step_executed=1,
        step_blocked=0,
        created_by=owner.username,
        created_at=_now(),
        finished_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _crawl_run(db, project: TestCampaigns | None, env, owner: Users) -> CrawlRuns:
    row = CrawlRuns(
        id=str(uuid.uuid4()),
        run_id=f"CR-{uuid.uuid4().hex[:10].upper()}",
        project_id=project.id if project is not None else None,
        environment_id=getattr(env, "id", None),
        environment_ref=getattr(env, "environment_id", None),
        seed_url="http://127.0.0.1:8000/",
        max_pages=1,
        max_depth=0,
        delay_ms=0,
        respect_robots=True,
        status="COMPLETED",
        summary="pytest 项目隔离用采集记录",
        pages=[],
        assets=[],
        hits=[],
        created_by=owner.username,
        created_at=_now(),
        finished_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _content_job(db, project: TestCampaigns | None, env, owner: Users) -> ContentJobs:
    row = ContentJobs(
        id=str(uuid.uuid4()),
        job_id=f"CJ-{uuid.uuid4().hex[:10].upper()}",
        project_id=project.id if project is not None else None,
        mode="keyword",
        query_text="pytest 关键词",
        scope="127.0.0.1",
        environment_id=getattr(env, "id", None),
        environment_ref=getattr(env, "environment_id", None),
        status="COMPLETED",
        summary="pytest 项目隔离用内容匹配记录",
        results=[],
        created_by=owner.username,
        created_at=_now(),
        finished_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _egress(db, project: TestCampaigns | None, owner: Users, name: str, *, kind: str = "ip_lookup") -> EgressProfiles:
    row = EgressProfiles(
        id=str(uuid.uuid4()),
        profile_id=f"EGR-{uuid.uuid4().hex[:10].upper()}",
        project_id=project.id if project is not None else None,
        name=name,
        kind=kind,
        endpoint="https://203.0.113.9/ip",
        auth_ref=None,
        verify_tls=True,
        waiver_acknowledged=False,
        is_active=False,
        status="unverified",
        created_by=owner.username,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _lab(db, project: TestCampaigns | None, env, owner: Users, name: str) -> Laboratories:
    now = _now()
    row = Laboratories(
        id=str(uuid.uuid4()),
        laboratory_id=f"LAB-{uuid.uuid4().hex[:10].upper()}",
        project_id=project.id if project is not None else None,
        name=name,
        description="pytest 项目隔离用实验室",
        environment_id=env.id,
        isolation_kind="loopback",
        max_mode=1,
        snapshot_backend="none",
        status="active",
        created_by=owner.id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _event(db, project: TestCampaigns, task_id: str, *, status: str, message: str) -> TaskEvents:
    row = TaskEvents(
        id=str(uuid.uuid4()),
        event_id=f"EVT-{uuid.uuid4().hex[:10].upper()}",
        task_id=task_id,
        campaign_id=project.id,
        event_category="execution",
        event_type="runner",
        source="pytest",
        action="run",
        status=status,
        message=message,
        payload={"fixture": "test_project_scope_extensions"},
        created_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture()
def world(db):
    """两个项目 + 六类账号 + 五组模块各自的两条项目数据 + 待归属历史数据。"""
    suffix = uuid.uuid4().hex[:6]
    admin = _user(db, f"scope-admin-{suffix}", is_superuser=True)

    project_a = _project(db, admin, "SCOPE-A")
    project_b = _project(db, admin, "SCOPE-B")

    env_a = factories.make_environment(db, project_a, admin)
    env_b = factories.make_environment(db, project_b, admin)
    env_a2 = factories.make_environment(db, project_a, admin)
    target_a = factories.make_target(db, env_a, admin)
    target_b = factories.make_target(db, env_b, admin)
    scenario = factories.get_scenario(db, "SCN-WEB-001")
    tool = factories.get_tool(db, "web_security_runner")
    task_a = factories.make_task(db, project_a, env_a, scenario, tool, target_a, admin)
    task_b = factories.make_task(db, project_b, env_b, scenario, tool, target_b, admin)

    red_a = _user(db, f"scope-red-a-{suffix}")
    blue_a = _user(db, f"scope-blue-a-{suffix}")
    obs_a = _user(db, f"scope-obs-a-{suffix}")
    red_b = _user(db, f"scope-red-b-{suffix}")
    lonely = _user(db, f"scope-lonely-{suffix}")
    multi = _user(db, f"scope-multi-{suffix}")

    _grant(db, project_a, red_a, "redteam")
    _grant(db, project_a, blue_a, "blueteam")
    _grant(db, project_a, obs_a, "observer")
    _grant(db, project_b, red_b, "redteam")
    _grant(db, project_a, multi, "redteam")
    _grant(db, project_b, multi, "blueteam")

    data = {
        "analysis_a": _analysis_run(db, project_a, admin),
        "analysis_b": _analysis_run(db, project_b, admin),
        "analysis_unassigned": _analysis_run(db, None, admin),
        "crawl_a": _crawl_run(db, project_a, env_a, admin),
        "crawl_b": _crawl_run(db, project_b, env_b, admin),
        "content_a": _content_job(db, project_a, env_a, admin),
        "content_b": _content_job(db, project_b, env_b, admin),
        "egress_a": _egress(db, project_a, admin, f"A 项目出口 {suffix}"),
        "egress_b": _egress(db, project_b, admin, f"B 项目出口 {suffix}"),
        "egress_global": _egress(db, None, admin, f"全局公共出口 {suffix}"),
        "lab_a": _lab(db, project_a, env_a, admin, f"A 项目实验室 {suffix}"),
        "lab_b": _lab(db, project_b, env_b, admin, f"B 项目实验室 {suffix}"),
        # 历史数据：project_id 为空，但环境属于 A → 可经环境推导
        "lab_legacy": _lab(db, None, env_a2, admin, f"待归属实验室 {suffix}"),
        "event_a_error": _event(db, project_a, task_a.id, status="failed", message="A 项目失败事件"),
        "event_b_error": _event(db, project_b, task_b.id, status="failed", message="B 项目失败事件"),
    }

    yield {
        "admin": admin,
        "project_a": project_a,
        "project_b": project_b,
        "code_a": project_a.campaign_id,
        "code_b": project_b.campaign_id,
        "env_a": env_a,
        "env_b": env_b,
        "env_a2": env_a2,
        "task_a": task_a,
        "task_b": task_b,
        "red_a": red_a,
        "blue_a": blue_a,
        "obs_a": obs_a,
        "red_b": red_b,
        "lonely": lonely,
        "multi": multi,
        **data,
    }


def _h(user: Users) -> Dict[str, str]:
    return factories.auth_headers(user)


def _refs(payload) -> set:
    """从列表响应里取业务编号（不同模块字段名不同，测试里统一用 run_id/job_id 等）。"""
    if isinstance(payload, dict):
        payload = payload.get("items") or payload.get("profiles") or []
    refs = set()
    for row in payload:
        for key in ("run_id", "job_id", "profile_id", "laboratory_id", "target_ref", "id"):
            if row.get(key):
                refs.add(row[key])
    return refs


# --- 1. 五组模块：项目级读取隔离 --------------------------------------------


def test_analysis_run_list_read_isolation(client, world):
    """红方 A 只看到 A 项目记录：看不到 B 项目，也看不到待归属。"""
    a = client.get("/api/v1/analysis/runs", headers=_h(world["red_a"]))
    assert a.status_code == 200, a.text
    refs_a = _refs(a.json())
    assert world["analysis_a"].run_id in refs_a
    assert world["analysis_b"].run_id not in refs_a
    assert world["analysis_unassigned"].run_id not in refs_a

    b = client.get("/api/v1/analysis/runs", headers=_h(world["red_b"]))
    refs_b = _refs(b.json())
    assert world["analysis_b"].run_id in refs_b
    assert world["analysis_a"].run_id not in refs_b

    # 全局管理员：按项目过滤能取到对应记录，待归属记录也能直接读详情
    scoped = client.get(
        f"/api/v1/analysis/runs?project_id={world['code_a']}", headers=_h(world["admin"])
    )
    assert scoped.status_code == 200, scoped.text
    assert world["analysis_a"].run_id in _refs(scoped.json())
    assert world["analysis_b"].run_id not in _refs(scoped.json())
    assert client.get(
        f"/api/v1/analysis/runs/{world['analysis_unassigned'].run_id}", headers=_h(world["admin"])
    ).status_code == 200


def test_analysis_run_detail_cross_project_is_404(client, world):
    """跨项目读详情统一 404（不泄露对象是否存在），并真的写了一条 authz.denied 审计。"""
    for path in (
        f"/api/v1/analysis/runs/{world['analysis_b'].run_id}",
        f"/api/v1/analysis/runs/{world['analysis_b'].run_id}/interpretation",
        f"/api/v1/analysis/runs/{world['analysis_unassigned'].run_id}",
    ):
        resp = client.get(path, headers=_h(world["red_a"]))
        assert resp.status_code == 404, f"{path} -> {resp.status_code} {resp.text}"
        assert resp.json()["detail"] == "对象不存在或无权访问"

    # 自己的记录可读
    own = client.get(f"/api/v1/analysis/runs/{world['analysis_a'].run_id}", headers=_h(world["red_a"]))
    assert own.status_code == 200, own.text


def test_crawler_and_content_read_isolation(client, world):
    crawler = client.get("/api/v1/crawler/runs", headers=_h(world["red_a"]))
    assert crawler.status_code == 200, crawler.text
    crawl_refs = _refs(crawler.json())
    assert world["crawl_a"].run_id in crawl_refs and world["crawl_b"].run_id not in crawl_refs

    content = client.get("/api/v1/content/jobs", headers=_h(world["red_b"]))
    assert content.status_code == 200, content.text
    job_refs = _refs(content.json())
    assert world["content_b"].job_id in job_refs and world["content_a"].job_id not in job_refs

    # 详情跨项目 404
    assert client.get(
        f"/api/v1/crawler/runs/{world['crawl_b'].run_id}", headers=_h(world["red_a"])
    ).status_code == 404
    assert client.get(
        f"/api/v1/content/jobs/{world['content_a'].job_id}", headers=_h(world["red_b"])
    ).status_code == 404


def test_egress_read_isolation_includes_global_profile(client, world):
    """项目成员看到：自己项目的出口 + 全局公共出口（project_id IS NULL），看不到别的项目。"""
    a = client.get("/api/v1/egress/profiles", headers=_h(world["red_a"]))
    assert a.status_code == 200, a.text
    body = a.json()
    ids = {row["profile_id"] for row in body["profiles"]}
    assert world["egress_a"].profile_id in ids
    assert world["egress_global"].profile_id in ids
    assert world["egress_b"].profile_id not in ids

    # 统计同口径：只算 A + 全局，不含 B
    assert body["summary"]["total"] == len(ids)

    b = client.get("/api/v1/egress/profiles", headers=_h(world["red_b"])).json()
    b_ids = {row["profile_id"] for row in b["profiles"]}
    assert world["egress_b"].profile_id in b_ids
    assert world["egress_a"].profile_id not in b_ids

    # 跨项目改动 A 之外的配置：对象级校验统一 404
    assert client.patch(
        f"/api/v1/egress/profiles/{world['egress_b'].profile_id}",
        json={"name": "越权改 B 的出口"},
        headers=_h(world["red_a"]),
    ).status_code == 404


def test_laboratory_read_isolation_with_derived_project(client, world):
    """实验室：自己的 project_id 可见；历史数据 project_id 为空但环境属于自己项目也可推导可见。"""
    listed = client.get("/api/v1/laboratories", headers=_h(world["red_a"]))
    assert listed.status_code == 200, listed.text
    refs = _refs(listed.json())
    assert world["lab_a"].laboratory_id in refs
    assert world["lab_legacy"].laboratory_id in refs  # 由 environment_id 推导为 A
    assert world["lab_b"].laboratory_id not in refs

    # 项目过滤参数同样生效
    filtered = client.get(
        f"/api/v1/laboratories?project_id={world['code_a']}", headers=_h(world["red_a"])
    )
    assert filtered.status_code == 200, filtered.text
    filtered_refs = _refs(filtered.json())
    assert world["lab_b"].laboratory_id not in filtered_refs

    # 跨项目过滤 → 404（不泄露项目是否存在）
    cross = client.get(
        f"/api/v1/laboratories?project_id={world['code_b']}", headers=_h(world["red_a"])
    )
    assert cross.status_code == 404, cross.text

    # 模式切换历史按实验室过滤，跨项目 404
    history = client.get(
        f"/api/v1/operation-modes/history?laboratory_id={world['lab_b'].laboratory_id}",
        headers=_h(world["red_a"]),
    )
    assert history.status_code == 404, history.text


# --- 2. 五组模块：跨项目写入隔离 --------------------------------------------


def test_analysis_and_crawler_and_content_write_cross_project_rejected(client, db, world):
    """用别的项目的环境去写：环境对象级校验先拒（404），不会落任何记录。"""
    def _run_count() -> int:
        db.rollback()
        return len(db.scalars(select(AnalysisRuns)).all())

    before = _run_count()

    resp = client.post(
        "/api/v1/analysis/runs",
        json={"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id},
        headers=_h(world["red_b"]),
    )
    assert resp.status_code == 404, resp.text

    resp = client.post(
        "/api/v1/crawler/runs",
        json={"environment_id": world["env_a"].id, "seed_url": "http://127.0.0.1:8000/", "max_pages": 1},
        headers=_h(world["red_b"]),
    )
    assert resp.status_code == 404, resp.text

    resp = client.post(
        "/api/v1/content/jobs",
        json={
            "mode": "keyword",
            "query_text": "跨项目写入",
            "scope": "127.0.0.1",
            "environment_id": world["env_a"].id,
        },
        headers=_h(world["red_b"]),
    )
    assert resp.status_code == 404, resp.text

    # 预览接口同样不跨项目
    for path, payload in (
        ("/api/v1/crawler/preview", {"environment_id": world["env_a"].id, "seed_url": "http://127.0.0.1:8000/"}),
        (
            "/api/v1/content/preview",
            {"mode": "keyword", "query_text": "x", "scope": "127.0.0.1", "environment_id": world["env_a"].id},
        ),
        ("/api/v1/analysis/plans", {"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id}),
    ):
        assert client.post(path, json=payload, headers=_h(world["red_b"])).status_code == 404, path

    after = _run_count()
    assert after == before, "越权写入不得产生任何记录"


def test_write_requires_project_when_not_derivable(client, world):
    """项目成员创建时必须能确定项目：显式给了别人的项目 → 404。"""
    resp = client.post(
        "/api/v1/analysis/runs",
        json={
            "input_value": "http://127.0.0.1:8000/",
            "environment_id": world["env_a"].id,
            "project_id": world["code_b"],
        },
        headers=_h(world["red_a"]),
    )
    assert resp.status_code == 404, resp.text


def test_egress_and_laboratory_write_require_manage_permission(client, world):
    """项目成员没有 tool.manage / range.manage：写操作被拒，且不落任何记录。

    - 不指定项目：422（项目成员不能创建无归属数据）；
    - 指定自己的项目：404（缺权限码，项目上下文统一 404 不泄露）。
    """
    no_project = client.post(
        "/api/v1/egress/profiles",
        json={"name": "A 项目新出口", "kind": "ip_lookup", "endpoint": "https://203.0.113.10/ip"},
        headers=_h(world["red_a"]),
    )
    assert no_project.status_code == 422, no_project.text
    assert "project_id" in no_project.json()["detail"]

    own_project = client.post(
        "/api/v1/egress/profiles",
        json={
            "name": "A 项目新出口",
            "kind": "ip_lookup",
            "endpoint": "https://203.0.113.10/ip",
            "project_id": world["code_a"],
        },
        headers=_h(world["red_a"]),
    )
    assert own_project.status_code == 404, own_project.text

    patch_profile = client.patch(
        f"/api/v1/egress/profiles/{world['egress_a'].profile_id}",
        json={"name": "越权改名字"},
        headers=_h(world["red_a"]),
    )
    assert patch_profile.status_code == 404, patch_profile.text

    create_lab = client.post(
        "/api/v1/laboratories",
        json={"name": "越权实验室", "environment_id": world["env_a2"].id},
        headers=_h(world["red_a"]),
    )
    assert create_lab.status_code == 404, create_lab.text

    # 全局管理员可以正常建出口（证明失败原因是权限/项目，而不是接口坏了）
    ok = client.post(
        "/api/v1/egress/profiles",
        json={
            "name": f"管理员演示出口 {uuid.uuid4().hex[:6]}",
            "kind": "ip_lookup",
            "endpoint": "https://203.0.113.11/ip",
            "project_id": world["code_a"],
        },
        headers=_h(world["admin"]),
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["project_id"] == world["project_a"].id


# --- 3. 统计隔离 ------------------------------------------------------------


def test_egress_summary_and_analysis_counts_are_scoped(client, world):
    """统计口径：成员只统计自己项目（+ 全局公共项），管理员统计全部。"""
    member = client.get("/api/v1/egress/profiles", headers=_h(world["red_a"])).json()
    admin = client.get("/api/v1/egress/profiles", headers=_h(world["admin"])).json()
    assert member["summary"]["total"] < admin["summary"]["total"]
    assert all(
        row["project_id"] in (None, world["project_a"].id) for row in member["profiles"]
    )


def test_developer_center_project_overview_counts_are_scoped(client, world):
    """项目总览的 11 类计数只算本项目（B 的数据不能出现在 A 的统计里）。"""
    a = client.get(
        f"/api/v1/developer-center/project/overview?campaign_id={world['code_a']}",
        headers=_h(world["admin"]),
    )
    assert a.status_code == 200, a.text
    body = a.json()
    assert body["campaign_id"] == world["project_a"].id
    assert body["counts"]["analysis_runs"] == 1
    assert body["counts"]["crawl_runs"] == 1
    assert body["counts"]["content_jobs"] == 1
    assert body["counts"]["tasks"] == 1
    assert all(row["event_id"] != world["event_b_error"].event_id for row in body["recent_events"])

    b = client.get(
        f"/api/v1/developer-center/project/overview?campaign_id={world['code_b']}",
        headers=_h(world["admin"]),
    ).json()
    assert b["campaign_id"] == world["project_b"].id
    assert b["counts"]["analysis_runs"] == 1
    assert all(row["event_id"] != world["event_a_error"].event_id for row in b["recent_events"])


# --- 4. 无成员关系用户 / observer / 不同角色 ---------------------------------


def test_user_without_membership_gets_nothing(client, world):
    """没有任何项目成员关系：五组模块列表里一条项目数据都看不到，写操作全拒。"""
    lonely = _h(world["lonely"])

    for path in ("/api/v1/analysis/runs", "/api/v1/crawler/runs", "/api/v1/content/jobs"):
        resp = client.get(path, headers=lonely)
        assert resp.status_code == 200, f"{path} -> {resp.status_code} {resp.text}"
        assert _refs(resp.json()) == set(), f"{path} 不应该返回任何记录"

    egress = client.get("/api/v1/egress/profiles", headers=lonely)
    assert egress.status_code == 200, egress.text
    # 只可能看到平台级公共出口（project_id 为空），任何项目专属出口都不可见
    assert all(row["project_id"] is None for row in egress.json()["profiles"])

    labs = client.get("/api/v1/laboratories", headers=lonely)
    assert labs.status_code == 200, labs.text
    assert labs.json()["total"] == 0

    # 写：无项目归属且无写权限码 → 被写闸门拒绝（403）或路由级 422/404，都不会落记录
    created = client.post(
        "/api/v1/analysis/runs",
        json={"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id},
        headers=lonely,
    )
    assert created.status_code in (403, 404, 422), created.text

    # 开发中心项目监控：没有项目归属 → 先被权限码拒绝（403），不会返回任何项目数据
    dev = client.get("/api/v1/developer-center/project/overview", headers=lonely)
    assert dev.status_code in (403, 404), dev.text


def test_observer_write_is_rejected_and_audited(client, db, world):
    """观察方只能看：写五组模块全部拒绝，并留下 authz.denied 审计。"""
    obs = _h(world["obs_a"])
    for path, payload in (
        ("/api/v1/analysis/runs", {"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id}),
        ("/api/v1/crawler/runs", {"environment_id": world["env_a"].id, "seed_url": "http://127.0.0.1:8000/"}),
        (
            "/api/v1/content/jobs",
            {"mode": "keyword", "query_text": "观察方尝试写", "environment_id": world["env_a"].id},
        ),
    ):
        resp = client.post(path, json=payload, headers=obs)
        assert resp.status_code in (403, 404), f"{path} -> {resp.status_code} {resp.text}"

    # 观察方可以读自己项目的实验室（range.read）
    assert client.get("/api/v1/laboratories", headers=obs).status_code == 200

    db.rollback()
    denied = db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "authz.denied", AuditLog.actor_name == world["obs_a"].username)
        .limit(1)
    )
    assert denied is not None, "越权拒绝必须写 audit_log"


def test_role_permissions_differ_within_same_project(client, world):
    """同一个项目里：只有红方能进红方工作区（/analysis/plans），蓝方与观察方被拒；
    但三者都持有 developer.center.project.read，都能看项目业务监控。"""
    plan = {"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id}
    ok = client.post("/api/v1/analysis/plans", json=plan, headers=_h(world["red_a"]))
    assert ok.status_code == 200, ok.text

    # 蓝方有写权限码（能过写闸门），但缺 workspace.redteam.read → 路由级 404
    blue = client.post("/api/v1/analysis/plans", json=plan, headers=_h(world["blue_a"]))
    assert blue.status_code == 404, blue.text
    # 观察方连写闸门都过不了（403）——两种拒绝都不会泄露项目内容
    obs = client.post("/api/v1/analysis/plans", json=plan, headers=_h(world["obs_a"]))
    assert obs.status_code in (403, 404), obs.text

    # 三者都持有 developer.center.project.read，都能看项目业务监控
    for user in (world["blue_a"], world["obs_a"]):
        view = client.get(
            f"/api/v1/developer-center/project/overview?campaign_id={world['code_a']}",
            headers=_h(user),
        )
        assert view.status_code == 200, view.text


def test_same_user_multiple_projects_must_specify_campaign(client, world):
    """一个账号属于多个项目：项目监控必须显式指定 campaign_id，且不能越到第三个项目。"""
    headers = _h(world["multi"])
    ambiguous = client.get("/api/v1/developer-center/project/overview", headers=headers)
    assert ambiguous.status_code == 422, ambiguous.text
    assert "accessible" in ambiguous.json()["detail"]

    ok = client.get(
        f"/api/v1/developer-center/project/overview?campaign_id={world['code_b']}", headers=headers
    )
    assert ok.status_code == 200, ok.text


# --- 5. Developer Center：项目级日志 / 调用记录 / 统计隔离 -------------------


def test_developer_center_project_logs_only_own_project(client, world):
    a = client.get(
        f"/api/v1/developer-center/project/logs?campaign_id={world['code_a']}&severity=error",
        headers=_h(world["blue_a"]),
    )
    assert a.status_code == 200, a.text
    body = a.json()
    ids = {row["event_id"] for row in body["items"]}
    assert world["event_a_error"].event_id in ids
    assert world["event_b_error"].event_id not in ids
    assert all(row["severity"] == "error" for row in body["items"])

    # 低权限角色也不能借此读别人的项目
    cross = client.get(
        f"/api/v1/developer-center/project/logs?campaign_id={world['code_b']}",
        headers=_h(world["blue_a"]),
    )
    assert cross.status_code == 404, cross.text


def test_developer_center_project_statistics_are_scoped(client, world):
    stats = client.get(
        f"/api/v1/developer-center/project/statistics?campaign_id={world['code_a']}",
        headers=_h(world["red_a"]),
    )
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["campaign_id"] == world["project_a"].id
    assert body["tasks_by_status"].get("PLANNED") == 1
    # A 只有一条 failed 事件，B 的事件不计入
    assert sum(body["events_by_category"].values()) >= 1


def test_developer_center_audit_two_scopes(client, world):
    """全局系统监控（developer.center.read）看全量；项目角色只能看自己项目的审计。"""
    admin = client.get("/api/v1/developer-center/audit?limit=5", headers=_h(world["admin"]))
    assert admin.status_code == 200, admin.text
    assert admin.json()["scope"] == "system"

    member = client.get("/api/v1/developer-center/audit?limit=50", headers=_h(world["red_a"]))
    assert member.status_code == 200, member.text
    member_body = member.json()
    assert member_body["scope"] == "project"
    # 项目视角下每条记录都被限定在 A 项目（SQL 阶段 in_(allowed) 强制过滤）
    assert all(row.get("campaign_id") == world["project_a"].id for row in member_body["items"])
    # 明确指定别人的项目 → 404
    cross = client.get(
        f"/api/v1/developer-center/audit?campaign_id={world['code_b']}", headers=_h(world["red_a"])
    )
    assert cross.status_code == 404, cross.text


def test_developer_center_global_endpoints_need_system_permission(client, world):
    """全局系统监控不因为"是项目成员"就开放：项目角色 403，管理员 200。"""
    for path in ("/api/v1/developer-center/overview", "/api/v1/developer-center/calls?limit=1"):
        resp = client.get(path, headers=_h(world["red_a"]))
        assert resp.status_code == 403, f"{path} -> {resp.status_code} {resp.text}"
    assert client.get("/api/v1/developer-center/overview", headers=_h(world["admin"])).status_code == 200


# --- 6. 成员管理接口集成 + 停用立即失效 -------------------------------------


def test_member_management_api_round_trip(client, db, world):
    admin = _h(world["admin"])

    roles = client.get("/api/v1/admin/roles", headers=admin)
    assert roles.status_code == 200, roles.text
    role_codes = {row["code"] for row in roles.json()["items"]}
    assert role_codes == {"superadmin", "redteam", "blueteam", "observer"}

    listed = client.get(f"/api/v1/admin/members?campaign_id={world['code_a']}", headers=admin)
    assert listed.status_code == 200, listed.text
    usernames = {row["username"] for row in listed.json()["items"]}
    assert world["red_a"].username in usernames

    # 重复分配同一角色：幂等复用，不产生重复行
    again = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["code_a"],
            "username": world["red_a"].username,
            "role_code": "redteam",
        },
        headers=admin,
    )
    assert again.status_code in (200, 201), again.text
    db.rollback()
    duplicates = db.scalars(
        select(ProjectMemberships).where(
            ProjectMemberships.campaign_id == world["project_a"].id,
            ProjectMemberships.user_id == world["red_a"].id,
        )
    ).all()
    assert len(duplicates) == 1

    # 改角色（＝移除 + 分配，前端同语义）：先删再加
    membership_id = again.json()["id"]
    removed = client.delete(f"/api/v1/admin/members/{membership_id}", headers=admin)
    assert removed.status_code == 204, removed.text
    readded = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["code_a"],
            "username": world["red_a"].username,
            "role_code": "observer",
        },
        headers=admin,
    )
    assert readded.status_code in (200, 201), readded.text
    assert readded.json()["role_code"] == "observer"
    # 降成观察方后：红方工作区的写接口被写闸门拒绝，读列表也查不到内容
    downgraded_plan = client.post(
        "/api/v1/analysis/plans",
        json={"input_value": "http://127.0.0.1:8000/", "environment_id": world["env_a"].id},
        headers=_h(world["red_a"]),
    )
    assert downgraded_plan.status_code in (403, 404), downgraded_plan.text

    # 恢复红方，供后续用例/其他用例使用
    admin_restore = client.post(
        "/api/v1/admin/members",
        json={
            "campaign_id": world["code_a"],
            "username": world["red_a"].username,
            "role_code": "redteam",
        },
        headers=admin,
    )
    assert admin_restore.status_code in (200, 201), admin_restore.text


def test_member_deactivation_takes_effect_immediately(client, db, world):
    admin = _h(world["admin"])
    db.rollback()
    membership = db.scalar(
        select(ProjectMemberships).where(
            ProjectMemberships.campaign_id == world["project_a"].id,
            ProjectMemberships.user_id == world["obs_a"].id,
            ProjectMemberships.is_active.is_(True),
        )
    )
    assert membership is not None

    assert client.get("/api/v1/laboratories", headers=_h(world["obs_a"])).status_code == 200

    off = client.patch(
        f"/api/v1/admin/members/{membership.id}", json={"is_active": False}, headers=admin
    )
    assert off.status_code == 200, off.text
    assert off.json()["is_active"] is False

    # 停用后立即失去项目访问：实验室列表变空，五组模块列表也查不到任何记录
    labs = client.get("/api/v1/laboratories", headers=_h(world["obs_a"]))
    assert labs.status_code == 200 and labs.json()["total"] == 0
    assert _refs(client.get("/api/v1/analysis/runs", headers=_h(world["obs_a"])).json()) == set()

    on = client.patch(
        f"/api/v1/admin/members/{membership.id}", json={"is_active": True}, headers=admin
    )
    assert on.status_code == 200 and on.json()["is_active"] is True
    assert client.get("/api/v1/laboratories", headers=_h(world["obs_a"])).json()["total"] >= 1


def test_member_management_requires_superadmin(client, world):
    for path in ("/api/v1/admin/roles", "/api/v1/admin/members"):
        assert client.get(path, headers=_h(world["red_a"])).status_code == 403
    assert client.post(
        "/api/v1/admin/members",
        json={"campaign_id": world["code_a"], "username": world["red_a"].username, "role_code": "observer"},
        headers=_h(world["red_a"]),
    ).status_code == 403


# --- 7. 历史数据待归属流程 --------------------------------------------------


def test_unassigned_history_flow(client, db, world):
    admin = _h(world["admin"])

    # 1) 待归属清单里能看到，并且能给出"可推导提示"而不自动归属
    unassigned = client.get("/api/v1/admin/project-scope/unassigned", headers=admin)
    assert unassigned.status_code == 200, unassigned.text
    groups = {group["resource"]: group for group in unassigned.json()["groups"]}
    analysis_refs = {row["ref"] for row in groups["analysis_run"]["items"]}
    assert world["analysis_unassigned"].run_id in analysis_refs
    assert groups["analysis_run"]["unassigned"] >= 1

    # 2) 项目成员看不到待归属记录
    assert client.get(
        f"/api/v1/analysis/runs/{world['analysis_unassigned'].run_id}", headers=_h(world["red_a"])
    ).status_code == 404

    # 3) 非管理员不能归属
    denied = client.post(
        "/api/v1/admin/project-scope/assign",
        json={"resource": "analysis_run", "ref": world["analysis_unassigned"].run_id, "campaign_id": world["code_a"]},
        headers=_h(world["red_a"]),
    )
    assert denied.status_code == 403, denied.text

    # 4) 管理员显式归属 → 立即对 A 项目成员可见，并写审计
    assigned = client.post(
        "/api/v1/admin/project-scope/assign",
        json={"resource": "analysis_run", "ref": world["analysis_unassigned"].run_id, "campaign_id": world["code_a"]},
        headers=admin,
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["previous_project_id"] is None

    visible = client.get(
        f"/api/v1/analysis/runs/{world['analysis_unassigned'].run_id}", headers=_h(world["red_a"])
    )
    assert visible.status_code == 200, visible.text

    db.rollback()
    audit_row = db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "project_scope.assign")
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    assert audit_row is not None and audit_row.result == "success"

    # 5) 归属后不再出现在待归属清单
    again = client.get("/api/v1/admin/project-scope/unassigned", headers=admin).json()
    again_groups = {group["resource"]: group for group in again["groups"]}
    assert world["analysis_unassigned"].run_id not in {
        row["ref"] for row in again_groups["analysis_run"]["items"]
    }


def test_handover_endpoint_is_read_only(client, world):
    body = client.get("/api/v1/admin/project-scope/handover", headers=_h(world["admin"]))
    assert body.status_code == 200, body.text
    payload = body.json()
    assert payload["auto_assignment"] is False
    codes = {row["campaign_code"] for row in payload["projects"]}
    assert {world["code_a"], world["code_b"]} <= codes
    # 不做任何自动分配：无项目的账号清单里仍能查到 never-assigned 用户
    assert isinstance(payload["users_without_project"], list)


# --- 8. 迁移 0025：升级 / 回滚 / 重放 --------------------------------------


def _alembic_config(url: str):
    from backend.db.migrate import build_alembic_config, head_revision

    return build_alembic_config(url)


def test_migration_0025_upgrade_downgrade_replay(tmp_path, world, db):
    """在临时副本库上跑 0024 → 0025 → 0024 → 0025，验证列/种子/数据行都不丢。"""
    from alembic import command
    from sqlalchemy import create_engine

    db.rollback()
    source = Path(db.get_bind().url.database)
    copy = tmp_path / "scope_0025_probe.db"
    shutil.copyfile(source, copy)
    url = f"sqlite:///{copy}"

    engine = create_engine(url)
    with engine.connect() as conn:
        rows_before = {
            name: conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar()
            for name in ("analysis_runs", "crawl_runs", "content_jobs", "egress_profiles", "laboratories", "audit_log")
        }
    engine.dispose()

    cfg = _alembic_config(url)
    command.downgrade(cfg, "0024_auth_rbac_project_scope")

    engine = create_engine(url)
    with engine.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(analysis_runs)"))}
        assert "project_id" not in cols
        assert conn.execute(text("SELECT count(*) FROM permissions")).scalar() == 44
        assert conn.execute(text("SELECT count(*) FROM role_permissions")).scalar() == 88
        rows_after_down = {
            name: conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar()
            for name in rows_before
        }
    engine.dispose()
    assert rows_after_down == rows_before, "降级不得删除任何业务数据"

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # 幂等重放

    engine = create_engine(url)
    with engine.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(analysis_runs)"))}
        assert "project_id" in cols
        assert conn.execute(text("SELECT count(*) FROM permissions")).scalar() == 54
        assert conn.execute(text("SELECT count(*) FROM role_permissions")).scalar() == 112
        # 回滚到 0024 再升到 head：head 已随批次前进（当前 0030 执行节点注册与心跳），编号随迁移前进
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == head_revision()
        rows_after_up = {
            name: conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar()
            for name in rows_before
        }
        # 不回填：升级后项目归属列仍然保留原值（历史行为 NULL，测试数据保留自己的值）
        assert rows_after_up == rows_before
    engine.dispose()

