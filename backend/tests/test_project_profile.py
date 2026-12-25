"""TASK-PI-001 专项测试：项目源码档案 + 只读 Git + 静态情报 + 跨项目隔离

覆盖用户批准范围里的每一条硬约束：

1. 读复用 `project.read`，写用 `developer.center.project.manage`（0026 新增，仅 superadmin）；
2. 非全局管理员在目标项目上没有成员关系时，读/写一律 404 —— 包括"持有全局管理码"的用户；
3. 项目 A 的成员不能读取项目 B 的仓库信息、Commit、扫描记录、扫描结果；
4. 只读 Git：只有白名单子命令，拒绝 URL / UNC / `~` / 相对路径 / 文件路径；
5. 静态扫描：不执行仓库代码，识别技术栈/依赖/入口/风险，结果落库 + 证据落盘；
6. 未实现能力在响应里显式标注 NOT_IMPLEMENTED（不允许被前端读成"已完成"）；
7. 迁移 0026 升 / 降 / 再升（独立临时库）。

所有断言基于真实数据库、真实 HTTP 调用（TestClient）、真实文件系统；不使用 mock。
"""

import hashlib
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import delete, select, text
from sqlalchemy.engine import make_url

from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, current_revision, run_migrations
from backend.db.models import (
    EvidenceRecords,
    Permissions,
    ProjectMemberships,
    ProjectProfiles,
    ProjectSourceScans,
    RolePermissions,
    Roles,
    TestCampaigns,
    UserRoles,
    Users,
)
from backend.services.project_profile import detectors, git_reader, scanner
from backend.tests import factories

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- 构造真实测试世界 -------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, *, is_superuser: bool = False) -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@pi.test",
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
    project.campaign_id = f"PRJ-PI{tag}-{uuid.uuid4().hex[:6].upper()}"
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _grant(db, project: TestCampaigns, user: Users, role_code: str):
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


def _h(user: Users) -> dict:
    return factories.auth_headers(user)


def _write(path: Path, content: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _synthetic_repo(root: Path, *, name: str) -> Path:
    """造一个"前端 + 少量后端"的合成仓库（内容全部为测试生成，不含任何真实凭据）。"""
    repo = root / name
    _write(repo / "package.json", '{"name":"demo","main":"src/main.tsx","dependencies":{"react":"^18.2.0","vite":"^5.0.0"},"devDependencies":{"vitest":"^1.0.0"},"scripts":{"dev":"vite","build":"vite build"}}')
    _write(repo / "src" / "main.tsx", "export const app = 1;\n")
    _write(repo / "src" / "App.tsx", "export default function App() { return null; }\n")
    _write(repo / "index.html", "<div id=root></div>\n")
    _write(repo / "Dockerfile", "FROM node:20\nCOPY . /app\n")
    _write(repo / ".env", "DEMO_MODE=1\n")
    _write(repo / "README.md", "# demo\n")
    return repo


class _World:
    def __init__(self, db, admin: Users, user_a: Users, user_b: Users, proj_a: TestCampaigns, proj_b: TestCampaigns, repo_a: Path, repo_b: Path):
        self.db = db
        self.admin = admin
        self.user_a = user_a
        self.user_b = user_b
        self.proj_a = proj_a
        self.proj_b = proj_b
        self.repo_a = repo_a
        self.repo_b = repo_b


@pytest.fixture()
def world(db, tmp_path) -> _World:
    """两个项目、两个普通成员（各自只在所属项目里）：A 是 redteam，B 是 observer。"""
    suffix = uuid.uuid4().hex[:6]
    admin = _user(db, f"pi-admin-{suffix}", is_superuser=True)
    user_a = _user(db, f"pi-member-a-{suffix}")
    user_b = _user(db, f"pi-member-b-{suffix}")
    proj_a = _project(db, admin, "A")
    proj_b = _project(db, admin, "B")
    _grant(db, proj_a, user_a, "redteam")
    _grant(db, proj_b, user_b, "observer")
    repo_a = _synthetic_repo(tmp_path, name="repo-a")
    repo_b = _synthetic_repo(tmp_path, name="repo-b")
    return _World(db, admin, user_a, user_b, proj_a, proj_b, repo_a, repo_b)


def _create_profile_and_scan(client, admin: Users, project: TestCampaigns, repo: Path):
    put = client.put(
        f"/api/v1/projects/{project.id}/profile",
        json={"source_kind": "local_repo", "repo_path": str(repo), "branch": "main"},
        headers=_h(admin),
    )
    assert put.status_code == 200, put.text
    scan = client.post(f"/api/v1/projects/{project.id}/source-scans", json={}, headers=_h(admin))
    assert scan.status_code == 201, scan.text
    return put.json(), scan.json()


# --- 1. 读权限复用 project.read / 写权限用新码 ---------------------------------


def test_profile_read_uses_project_read_for_member(client, world):
    resp = client.get(f"/api/v1/projects/{world.proj_a.id}/profile", headers=_h(world.user_a))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["exists"] is False
    assert body["project"]["campaign_id"] == world.proj_a.campaign_id
    assert body["profile_status"] == "absent"


def test_observer_member_can_read_but_cannot_manage(client, world):
    """observer 是只读身份：能看本项目的档案与扫描历史，不能建档案、不能起扫描。"""
    _create_profile_and_scan(client, world.admin, world.proj_b, world.repo_b)

    read = client.get(f"/api/v1/projects/{world.proj_b.id}/profile", headers=_h(world.user_b))
    assert read.status_code == 200, read.text
    assert read.json()["exists"] is True

    write = client.put(
        f"/api/v1/projects/{world.proj_b.id}/profile",
        json={"repo_path": str(world.repo_b)},
        headers=_h(world.user_b),
    )
    # observer 没有任何写权限码 → 全站只读闸门先返回 403；
    # 即便绕过闸门，路由内的 developer.center.project.manage 校验也会 404。
    assert write.status_code == 403

    scan = client.post(f"/api/v1/projects/{world.proj_b.id}/source-scans", json={}, headers=_h(world.user_b))
    assert scan.status_code == 403


def test_redteam_member_cannot_manage_profile(client, world):
    """redteam 有写权限码（19 个），但没有新增的项目管理码，因此不能改档案。"""
    resp = client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"repo_path": str(world.repo_a)},
        headers=_h(world.user_a),
    )
    assert resp.status_code == 404


def test_superadmin_can_manage_any_project(client, world):
    body, scan = _create_profile_and_scan(client, world.admin, world.proj_a, world.repo_a)
    assert body["exists"] is True
    assert scan["status"] == "SUCCEEDED"

    after = client.get(f"/api/v1/projects/{world.proj_a.id}/profile", headers=_h(world.admin)).json()
    assert after["profile_status"] == "scanned"
    assert after["last_scan_id"] == scan["scan_id"]
    assert after["tech_stack"]


# --- 2. 项目范围：跨项目一律 404（含"持有全局管理码"的用户）--------------------


def test_member_of_a_cannot_read_b_profile_or_scan(client, world):
    _create_profile_and_scan(client, world.admin, world.proj_a, world.repo_a)
    _, scan_b = _create_profile_and_scan(client, world.admin, world.proj_b, world.repo_b)

    # A 的成员读 B 的档案
    assert client.get(f"/api/v1/projects/{world.proj_b.id}/profile", headers=_h(world.user_a)).status_code == 404
    # 用 business code 也是一样（不因编号可猜而绕过）
    assert client.get(f"/api/v1/projects/{world.proj_b.campaign_id}/profile", headers=_h(world.user_a)).status_code == 404
    # A 的成员读 B 的扫描历史
    assert client.get(f"/api/v1/projects/{world.proj_b.id}/source-scans", headers=_h(world.user_a)).status_code == 404
    # A 的成员读 B 的扫描结果（B 自己的 scan_id）
    assert (
        client.get(
            f"/api/v1/projects/{world.proj_b.id}/source-scans/{scan_b['scan_id']}",
            headers=_h(world.user_a),
        ).status_code
        == 404
    )


def test_scan_record_is_scoped_even_under_own_project(client, world):
    """把 B 的 scan_id 拼到 A 的路径下同样 404：记录查询以项目为范围，不是全局 scan_id 查找。"""
    _, scan_a = _create_profile_and_scan(client, world.admin, world.proj_a, world.repo_a)
    _, scan_b = _create_profile_and_scan(client, world.admin, world.proj_b, world.repo_b)

    own = client.get(f"/api/v1/projects/{world.proj_a.id}/source-scans/{scan_a['scan_id']}", headers=_h(world.user_a))
    assert own.status_code == 200
    assert own.json()["commit_sha"] == scan_a["commit_sha"]

    foreign = client.get(
        f"/api/v1/projects/{world.proj_a.id}/source-scans/{scan_b['scan_id']}", headers=_h(world.user_a)
    )
    assert foreign.status_code == 404


def test_global_manage_code_without_membership_cannot_manage_other_project(client, db, world):
    """硬约束③：即使某用户"全局持有"该管理码，非目标项目成员也不能管理该项目。

    这里在测试库里临时造一个携带该权限码的全局角色（只存在于本测试进程的临时库，
    不改动产品种子），用来证明入口处的成员关系闸门先于权限码生效。
    """
    suffix = uuid.uuid4().hex[:6]
    role = Roles(
        id=str(uuid.uuid4()),
        code=f"pytest-pi-manager-{suffix}",
        name=f"pytest 项目管理者 {suffix}",
        description="仅测试用：验证权限码不能越过项目成员关系",
        is_system_role=False,
        scope="project",
    )
    db.add(role)
    db.flush()
    permission = db.scalar(select(Permissions).where(Permissions.codename == "developer.center.project.manage"))
    assert permission is not None
    db.add(RolePermissions(role_id=role.id, permission_id=permission.id, granted_at=_now()))
    user = _user(db, f"pi-global-manager-{suffix}")
    db.add(UserRoles(user_id=user.id, role_id=role.id, assigned_at=_now()))
    db.commit()

    try:
        _grant(db, world.proj_a, user, "observer")  # 只在 A 有成员关系

        # A：有成员关系 + 持有码 → 可以管理
        ok = client.put(
            f"/api/v1/projects/{world.proj_a.id}/profile",
            json={"source_kind": "local_repo", "repo_path": str(world.repo_a)},
            headers=_h(user),
        )
        assert ok.status_code == 200, ok.text

        # B：持有同一个码，但不是 B 的成员 → 404，而不是 403（不泄露项目是否存在）
        denied = client.put(
            f"/api/v1/projects/{world.proj_b.id}/profile",
            json={"source_kind": "local_repo", "repo_path": str(world.repo_b)},
            headers=_h(user),
        )
        assert denied.status_code == 404
        assert db.scalar(select(ProjectProfiles).where(ProjectProfiles.project_id == world.proj_b.id)) is None
    finally:
        # 本用例临时造的角色不能污染共享测试库里的"角色集合"断言
        db.rollback()
        db.execute(delete(RolePermissions).where(RolePermissions.role_id == role.id))
        db.execute(delete(UserRoles).where(UserRoles.role_id == role.id))
        db.execute(delete(ProjectMemberships).where(ProjectMemberships.user_id == user.id))
        db.execute(delete(ProjectProfiles).where(ProjectProfiles.project_id == world.proj_a.id))
        db.execute(delete(Roles).where(Roles.id == role.id))
        db.commit()


def test_user_without_membership_gets_404_on_both_projects(client, db, world):
    stranger = _user(db, f"pi-stranger-{uuid.uuid4().hex[:6]}")
    for project in (world.proj_a, world.proj_b):
        assert client.get(f"/api/v1/projects/{project.id}/profile", headers=_h(stranger)).status_code == 404
        assert client.get(f"/api/v1/projects/{project.id}/source-scans", headers=_h(stranger)).status_code == 404


# --- 3. 只读 Git 服务 ---------------------------------------------------------


def test_git_reader_whitelist_excludes_write_and_network_commands():
    assert git_reader.ALLOWED_SUBCOMMANDS == {"rev-parse", "ls-files", "status", "log", "show"}
    for forbidden in git_reader.FORBIDDEN_SUBCOMMANDS:
        assert forbidden not in git_reader.ALLOWED_SUBCOMMANDS


def test_git_reader_run_rejects_non_whitelisted_subcommand(tmp_path):
    with pytest.raises(ValueError):
        git_reader._run(tmp_path, ["clone", "https://example.com/x.git"])
    with pytest.raises(ValueError):
        git_reader._run(tmp_path, [])


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "relative/path",
        "../up",
        "~/repo",
        r"\\server\share",
        "//server/share",
        "https://example.com/org/repo.git",
        "git@example.com:org/repo.git",
    ],
)
def test_validate_repo_path_rejects_unsafe_inputs(raw):
    with pytest.raises(ValueError):
        git_reader.validate_repo_path(raw)


def test_validate_repo_path_rejects_missing_dir_and_plain_file(tmp_path):
    with pytest.raises(ValueError):
        git_reader.validate_repo_path(str(tmp_path / "not-exists"))
    plain = _write(tmp_path / "a.txt", "x")
    with pytest.raises(ValueError):
        git_reader.validate_repo_path(str(plain))


def test_git_reader_finds_git_binary_even_if_not_in_path(monkeypatch):
    """本机 git 不在 PATH 里（实测如此），必须能靠绝对路径回退找到。"""
    monkeypatch.setenv("PATH", "")
    binary = git_reader._git_binary()
    if binary is None:
        pytest.skip("本机未安装 git，跳过回退路径断言")
    assert Path(binary).is_file()


@pytest.mark.skipif(git_reader._git_binary() is None, reason="本机未安装 git")
def test_git_reader_reads_real_synthetic_repo(tmp_path):
    repo = tmp_path / "gitrepo"
    repo.mkdir()
    git = git_reader._git_binary()
    env = dict(git_reader._clean_env())
    env.update({"GIT_AUTHOR_NAME": "pytest", "GIT_AUTHOR_EMAIL": "pytest@test.local"})
    env.update({"GIT_COMMITTER_NAME": "pytest", "GIT_COMMITTER_EMAIL": "pytest@test.local"})
    _write(repo / "README.md", "# synthetic\n")
    subprocess.run([git, "init", "-q"], cwd=repo, env=env, check=True, timeout=30)
    subprocess.run([git, "add", "."], cwd=repo, env=env, check=True, timeout=30)
    subprocess.run([git, "commit", "-q", "-m", "synthetic initial commit"], cwd=repo, env=env, check=True, timeout=30)

    info = git_reader.read_git_info(str(repo))
    assert info.available is True and info.is_work_tree is True
    assert info.commit_sha and len(info.commit_sha) == 40
    assert info.commit_subject == "synthetic initial commit"
    assert info.file_total >= 1 and "README.md" in info.files
    assert info.dirty is False


# --- 4. 静态技术栈识别 -------------------------------------------------------

_KIND_CASES = [
    ("browser_extension", {"manifest.json": '{"manifest_version":3,"name":"demo"}'}),
    ("python", {"requirements.txt": "fastapi==0.115.0\n", "main.py": "print(1)\n"}),
    ("node", {"package.json": '{"name":"n","dependencies":{"express":"^4"}}', "server.js": ""}),
    ("web_frontend", {"package.json": '{"dependencies":{"react":"^18","vite":"^5"}}', "src/main.tsx": ""}),
    ("java", {"pom.xml": "<project><artifactId>demo</artifactId></project>", "src/main/java/App.java": ""}),
    ("go", {"go.mod": "module demo\n\nrequire (\n\tgithub.com/gin-gonic/gin v1.9.0\n)\n", "main.go": "package main\n"}),
    ("rust", {"Cargo.toml": "[package]\nname=\"demo\"\n\n[dependencies]\nserde = \"1\"\n", "src/main.rs": "fn main(){}\n"}),
    ("android", {"AndroidManifest.xml": "<manifest/>", "app/build.gradle": "dependencies {\n implementation 'androidx.appcompat:appcompat:1.6.1'\n}\n"}),
    ("ios", {"Info.plist": "<plist/>", "Podfile": "platform :ios, '17.0'\n"}),
    ("windows_desktop", {"Demo.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup><OutputType>WinExe</OutputType></PropertyGroup></Project>", "Program.cs": "class P{static void Main(){}}\n"}),
    ("docker", {"Dockerfile": "FROM alpine:3.20\nUSER app\n", "docker-compose.yml": "services:\n  app:\n    build: .\n"}),
]


@pytest.mark.parametrize("kind,markers", _KIND_CASES)
def test_detector_recognises_declared_kind(tmp_path, kind, markers):
    root = tmp_path / f"case-{kind}"
    for rel, content in markers.items():
        _write(root / rel, content)
    hits = detectors.detect(root)
    assert hits, f"{kind} 未被识别：文件 {sorted(markers)}"
    kinds = {hit["kind"] for hit in hits}
    assert kind in kinds, f"期望 {kind}，实际 {sorted(kinds)}"
    summary = detectors.summarize(hits)
    assert summary["primary_kind"]
    assert summary["tech_stack"]


def test_scan_detects_stack_dependencies_entrypoints_and_risks(world):
    result = scanner.scan_source(str(world.repo_a))
    assert result["status"] == "SUCCEEDED"
    assert result["primary_kind"] in {"web_frontend", "node"}
    languages = {item["name"] for item in result["languages"]}
    assert "TypeScript" in languages
    dependency_managers = {item["manager"]: item for item in result["dependencies"]}
    assert "npm" in dependency_managers
    packages = " ".join(dependency_managers["npm"]["packages"])
    assert "react" in packages and "vite" in packages
    entry_paths = {item["path"] for item in result["entrypoints"]}
    assert any(path.endswith("main.tsx") for path in entry_paths)
    risk_types = {item["type"] for item in result["risks"]}
    assert "sensitive_file_committed" in risk_types  # 仓库里放了 .env
    assert "docker_no_user" in risk_types  # Dockerfile 未声明 USER
    assert "Dockerfile" in result["configs"]


def test_scan_never_executes_repository_code(tmp_path):
    """仓库里放"一执行就留痕"的文件：扫描后这些标记文件必须不存在。"""
    repo = tmp_path / "trap-repo"
    marker = tmp_path / "executed.marker"
    _write(
        repo / "main.py",
        f"open(r'{marker}', 'w').write('executed')\n",
    )
    _write(repo / "package.json", '{"name":"trap","scripts":{"postinstall":"node install.js"}}')
    _write(repo / "install.js", f"require('fs').writeFileSync(r'{marker}','executed');\n")
    _write(repo / "run.sh", f"touch '{marker}'\n")

    result = scanner.scan_source(str(repo))
    assert result["status"] == "SUCCEEDED"
    assert not marker.exists(), "扫描过程执行了仓库内代码（出现执行标记文件）"
    risk_types = {item["type"] for item in result["risks"]}
    assert "npm_lifecycle_script" in risk_types  # 只提示，不执行


def test_scan_rejects_url_and_relative_path_with_blocked_status(tmp_path):
    for raw in ("https://example.com/org/repo.git", "relative/dir", ""):
        result = scanner.scan_source(raw if raw else None)
        assert result["status"] == "BLOCKED"
        assert result["error"]


# --- 5. 扫描落库 + 证据 ------------------------------------------------------


def test_scan_persists_record_and_evidence_file(client, db, world):
    _, scan = _create_profile_and_scan(client, world.admin, world.proj_a, world.repo_a)

    row = db.scalar(select(ProjectSourceScans).where(ProjectSourceScans.scan_id == scan["scan_id"]))
    assert row is not None
    assert row.project_id == world.proj_a.id
    assert row.status == "SUCCEEDED"
    assert row.evidence_id

    evidence = db.scalar(select(EvidenceRecords).where(EvidenceRecords.evidence_id == row.evidence_id))
    assert evidence is not None
    assert evidence.data_type == "project_source_scan"
    assert evidence.task_id is None
    stored = Path(evidence.storage_path)
    # storage_path 是相对证据根目录的路径，证据根在 conftest 里指到临时目录
    from backend.core.config import settings

    full = Path(settings.EVIDENCE_STORAGE_PATH) / stored
    assert full.is_file(), f"证据文件未落盘：{full}"
    assert hashlib.sha256(full.read_bytes()).hexdigest() == evidence.file_hash

    profile = db.scalar(select(ProjectProfiles).where(ProjectProfiles.project_id == world.proj_a.id))
    assert profile is not None
    assert profile.last_scan_id == scan["scan_id"]
    assert profile.commit_sha == scan["commit_sha"]

    listed = client.get(f"/api/v1/projects/{world.proj_a.id}/source-scans", headers=_h(world.user_a))
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
    assert all("languages" not in item for item in listed.json()["items"])  # 列表不带明细


def test_scan_without_configured_path_is_blocked_and_explained(client, db, world):
    created = client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"source_kind": "remote_git", "repo_url": "https://example.com/org/repo.git"},
        headers=_h(world.admin),
    )
    assert created.status_code == 200, created.text

    scan = client.post(f"/api/v1/projects/{world.proj_a.id}/source-scans", json={}, headers=_h(world.admin))
    assert scan.status_code == 201, scan.text
    body = scan.json()
    assert body["status"] == "BLOCKED"
    assert body["error"]

    profile = client.get(f"/api/v1/projects/{world.proj_a.id}/profile", headers=_h(world.admin)).json()
    assert profile["profile_status"] == "pending_owner"
    assert profile["pending_reason"]


def test_scan_endpoint_rejects_unsafe_path_override(client, world):
    for raw in ("../etc", "https://example.com/x.git", r"\\host\share"):
        resp = client.post(
            f"/api/v1/projects/{world.proj_a.id}/source-scans",
            json={"path": raw},
            headers=_h(world.admin),
        )
        assert resp.status_code == 422, f"{raw} → {resp.status_code}"


def test_profile_write_rejects_bad_inputs(client, world):
    # 非绝对/不存在的路径
    assert client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"repo_path": "relative/dir"},
        headers=_h(world.admin),
    ).status_code == 422
    # 远端地址不带协议
    assert client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"repo_url": "example.com/org/repo"},
        headers=_h(world.admin),
    ).status_code == 422
    # 来源类型不受支持
    assert client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"source_kind": "ftp_share"},
        headers=_h(world.admin),
    ).status_code == 422
    # 疑似明文凭据（含空格的长串）
    assert client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"credential_ref": "ghp_FAKE token with spaces"},
        headers=_h(world.admin),
    ).status_code == 422


def test_credential_ref_is_stored_as_reference_and_never_echoed(client, db, world):
    resp = client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={
            "source_kind": "local_repo",
            "repo_path": str(world.repo_a),
            "credential_ref": "vault://projects/demo/git-readonly",
        },
        headers=_h(world.admin),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_credential_ref"] is True
    assert "credential_ref" not in body  # 响应不回显引用值以外的内容，也不回显明文

    row = db.scalar(select(ProjectProfiles).where(ProjectProfiles.project_id == world.proj_a.id))
    assert row.credential_ref == "vault://projects/demo/git-readonly"


# --- 6. 未实现能力显式标注 ---------------------------------------------------


def test_unimplemented_capabilities_are_explicitly_marked(client, world):
    body = client.get(f"/api/v1/projects/{world.proj_a.id}/profile", headers=_h(world.admin)).json()
    caps = body["capabilities"]
    not_impl = {item["key"]: item["status"] for item in caps["not_implemented"]}
    assert not_impl == {
        "ai_inference": "NOT_IMPLEMENTED",
        "build": "NOT_IMPLEMENTED",
        "test_execution": "NOT_IMPLEMENTED",
        "deploy": "NOT_IMPLEMENTED",
        "runtime_logs": "NOT_IMPLEMENTED",
        "scheduled_tasks": "NOT_IMPLEMENTED",
    }
    implemented = {item["key"] for item in caps["implemented"]}
    assert {"source_association", "git_readonly", "tech_stack_detect", "static_scan"} <= implemented


# --- 7. 迁移 0026 升 / 降 / 再升 ---------------------------------------------


def test_migration_0026_roundtrip_on_isolated_database(tmp_path):
    db_path = tmp_path / "pi0026.db"
    url = f"sqlite:///{db_path}"
    revision = run_migrations(url, backup=False)
    # 迁移链 head：0026 之后新增 0027（TOOL-001 工具台账种子，不建表），head 随迁移前进
    assert revision == "0031_task_queue_workers"

    engine_url = make_url(url)
    import sqlite3

    con = sqlite3.connect(engine_url.database)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"project_profiles", "project_source_scans"} <= tables
        perm = con.execute(
            "SELECT id FROM permissions WHERE codename='developer.center.project.manage'"
        ).fetchone()
        assert perm is not None
        roles = [
            row[0]
            for row in con.execute(
                "SELECT r.code FROM role_permissions rp JOIN roles r ON r.id = rp.role_id WHERE rp.permission_id=?",
                (perm[0],),
            )
        ]
        assert roles == ["superadmin"]
        total_perms = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
        assert total_perms == len(__import__("backend.core.rbac_catalog", fromlist=["x"]).PERMISSIONS)
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, "0025_project_scope_extensions")
    assert current_revision(url) == "0025_project_scope_extensions"
    con = sqlite3.connect(engine_url.database)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not ({"project_profiles", "project_source_scans"} & tables)
        assert con.execute(
            "SELECT COUNT(*) FROM permissions WHERE codename='developer.center.project.manage'"
        ).fetchone()[0] == 0
    finally:
        con.close()

    assert run_migrations(url, backup=False) == "0031_task_queue_workers"
    con = sqlite3.connect(engine_url.database)
    try:
        assert con.execute("SELECT COUNT(*) FROM project_profiles").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM project_source_scans").fetchone()[0] == 0
    finally:
        con.close()


def test_profile_and_scan_tables_have_project_scoped_unique_and_index(client, db, world):
    """文件级不变量：一个项目只有一份档案；扫描记录按项目 + scan_id 可查。"""
    _create_profile_and_scan(client, world.admin, world.proj_a, world.repo_a)
    again = client.put(
        f"/api/v1/projects/{world.proj_a.id}/profile",
        json={"branch": "main"},
        headers=_h(world.admin),
    )
    assert again.status_code == 200
    count = db.execute(
        select(ProjectProfiles).where(ProjectProfiles.project_id == world.proj_a.id)
    ).scalars().all()
    assert len(count) == 1

