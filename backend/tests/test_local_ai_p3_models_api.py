"""TASK-LOCAL-AI-P3-001 (P3A-06/07/09): 模型领域生命周期、API、权限隔离与审计测试。

- 使用临时数据库（conftest 在导入前设置 DATABASE_URL 并迁移到 0036）；
- 模型存储根位于 tmp_path（仓库外），不触碰真实 MODEL_STORAGE_ROOT 或主库；
- 生命周期使用测试用 MockRuntimeAdapter 注入到 `model_service.get_runtime_adapter`，
  验证真实服务/API/权限/状态机代码路径；Mock 不通过生产配置启用。
"""
from __future__ import annotations

import hashlib
import struct
import uuid
from pathlib import Path

import pytest
from sqlalchemy import delete as sa_delete, select

from backend.core.security import hash_password
from backend.db.base import SessionLocal
from backend.db.models import (
    AuditLog,
    ModelArtifacts,
    ModelCapabilities,
    ModelInstances,
    ModelTestRuns,
    ModelVersions,
    Users,
)
from backend.domains.models import service as model_service
from backend.domains.models.storage import ModelStorageService
from backend.domains.model_runtimes.adapters.mock_adapter import MockRuntimeAdapter
from backend.domains.model_runtimes.process.process_monitor import verify_process_identity
from backend.domains.model_runtimes.registry import set_runtime_adapter_for_tests
from backend.tests.factories import auth_headers, grant_membership, make_project


def gguf_bytes(payload: bytes) -> bytes:
    return struct.pack("<4sIQQ", b"GGUF", 3, 2, 1) + payload


def make_user(db, *, is_superuser: bool = False) -> Users:
    suffix = uuid.uuid4().hex[:10]
    user = Users(
        id=str(uuid.uuid4()),
        username=f"p3-{'admin' if is_superuser else 'user'}-{suffix}",
        email=f"p3-{suffix}@test.local",
        password_hash=hash_password("Test@123456"),
        is_superuser=is_superuser,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


class P3Env:
    def __init__(self, root: Path, storage: ModelStorageService, mock: MockRuntimeAdapter) -> None:
        self.root = root
        self.storage = storage
        self.mock = mock
        self._seq = 0

    def write_file(self, rel: str | None = None, payload: bytes | None = None) -> tuple[str, str]:
        self._seq += 1
        rel = rel or f"models/model-{self._seq}-{uuid.uuid4().hex[:6]}.gguf"
        payload = payload if payload is not None else f"p3-payload-{uuid.uuid4().hex}".encode()
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = gguf_bytes(payload)
        path.write_bytes(data)
        return rel, hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def clean_model_tables():
    """模型领域表仅由本地模型中心测试使用；每个用例开始前清空，避免共享测试库基数互相污染。"""
    session = SessionLocal()
    try:
        for table in (ModelCapabilities, ModelTestRuns, ModelInstances, ModelVersions, ModelArtifacts):
            session.execute(sa_delete(table))
        session.commit()
    finally:
        session.close()
    yield


@pytest.fixture()
def p3_env(tmp_path, monkeypatch):
    repo = tmp_path / "fake_repo"
    repo.mkdir()
    root = tmp_path / "models_root"
    root.mkdir()
    storage = ModelStorageService(root, repo_root=repo)
    mock = MockRuntimeAdapter(port_start=18410, port_end=18460)
    model_service.set_storage_service_for_tests(storage)
    monkeypatch.setattr(model_service, "get_runtime_adapter", lambda: mock)
    env = P3Env(root, storage, mock)
    try:
        yield env
    finally:
        model_service.set_storage_service_for_tests(None)
        set_runtime_adapter_for_tests(None)


def register(client, headers, env: P3Env, *, name="测试模型", project_ref=None, caps=None, version="1.0", context_length=4096):
    rel, sha = env.write_file()
    body = {
        "name": name,
        "version": version,
        "storage_ref": rel,
        "expected_sha256": sha,
        "architecture": "llama",
        "quantization": "Q4_K_M",
        "context_length": context_length,
        "source": "pytest-synthetic",
        "capabilities": caps if caps is not None else ["chat"],
    }
    if project_ref is not None:
        body["project_ref"] = project_ref
    response = client.post("/api/v1/models", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json(), rel, sha


def create_instance(client, headers, model_ref, *, project_ref=None, version_ref=None, runtime_config=None):
    body = {}
    if project_ref is not None:
        body["project_ref"] = project_ref
    if version_ref is not None:
        body["version_ref"] = version_ref
    if runtime_config is not None:
        body["runtime_config"] = runtime_config
    return client.post(f"/api/v1/models/{model_ref}/instances", json=body, headers=headers)


def detail_code(response) -> str | None:
    try:
        data = response.json()
    except Exception:  # noqa: BLE001
        return None
    detail = data.get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    return None


# ---------------------------------------------------------------------------
# 认证 / 管理流程 / 安全输入 / 审计
# ---------------------------------------------------------------------------


def test_models_endpoints_require_authentication(client):
    for method, path in (
        ("get", "/api/v1/models"),
        ("get", "/api/v1/models/overview"),
        ("get", "/api/v1/models/instances"),
        ("post", "/api/v1/models/scan"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code == 401, (method, path, response.status_code)


def test_model_admin_register_scan_detail_patch_delete_and_audit(client, db, superuser, p3_env: P3Env):
    headers = auth_headers(superuser)
    rel, sha = p3_env.write_file("models/demo-admin.gguf", b"admin-flow-payload")

    scan = client.post("/api/v1/models/scan", headers=headers)
    assert scan.status_code == 200, scan.text
    scan_data = scan.json()
    assert scan_data["storage_available"] is True
    assert str(p3_env.root) not in scan.text
    item = next(i for i in scan_data["items"] if i["storage_ref"] == rel)
    assert item["valid"] is True and item["registered"] is False and item["sha256"] == sha

    body = {
        "name": "Demo-GGUF",
        "description": "synthetic registration",
        "version": "1.0",
        "storage_ref": rel,
        "architecture": "llama",
        "quantization": "Q4_K_M",
        "context_length": 4096,
        "source": "pytest",
        "expected_sha256": sha,
        "capabilities": ["chat", "completion"],
    }
    created = client.post("/api/v1/models", json=body, headers=headers)
    assert created.status_code == 201, created.text
    assert str(p3_env.root) not in created.text
    data = created.json()
    model_ref = data["model_ref"]
    assert model_ref.startswith("MDL-")
    assert data["status"] == "REGISTERED"
    assert data["project_ref"] is None
    assert data["latest_version"]["status"] == "AVAILABLE"
    assert data["latest_version"]["file_status"] == "VALID"
    assert data["latest_version"]["format"] == "GGUF"
    assert data["latest_version"]["storage_ref"] == rel
    assert data["latest_version"]["file_name"] == Path(rel).name
    assert data["latest_version"]["sha256"] == sha
    assert {c["capability_key"] for c in data["latest_version"]["capabilities"]} == {"chat", "completion"}
    assert all(c["verified"] is False for c in data["latest_version"]["capabilities"])
    assert data["can_load"] is True

    # 重复登记同 SHA -> 409，且错误不泄露路径
    dup = client.post("/api/v1/models", json=body, headers=headers)
    assert dup.status_code == 409
    assert detail_code(dup) == "MODEL_DUPLICATE"
    assert str(p3_env.root) not in dup.text

    scan2 = client.post("/api/v1/models/scan", headers=headers).json()
    item2 = next(i for i in scan2["items"] if i["storage_ref"] == rel)
    assert item2["registered"] is True and item2["duplicate"] is True
    assert item2["duplicate_of"]["artifact_ref"] == model_ref

    listing = client.get("/api/v1/models", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    assert any(m["model_ref"] == model_ref for m in listing.json()["items"])
    assert str(p3_env.root) not in listing.text

    detail = client.get(f"/api/v1/models/{model_ref}", headers=headers)
    assert detail.status_code == 200
    assert len(detail.json()["versions"]) == 1
    assert detail.json()["versions"][0]["version_ref"].startswith("MDV-")

    patched = client.patch(f"/api/v1/models/{model_ref}", json={"name": "Demo-Renamed", "description": "updated"}, headers=headers)
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "Demo-Renamed" and patched.json()["description"] == "updated"

    # 额外字段（任意命令/可执行文件）必须 422
    for bad_body in (
        {"name": "X", "storage_ref": rel, "executable": "C:/evil.exe"},
        {"name": "X", "storage_ref": rel, "argv": ["-m", "x"]},
        {"name": "X", "storage_ref": rel, "command": "calc"},
    ):
        assert client.post("/api/v1/models", json=bad_body, headers=headers).status_code == 422
    assert client.patch(f"/api/v1/models/{model_ref}", json={"executable": "x"}, headers=headers).status_code == 422

    deleted = client.delete(f"/api/v1/models/{model_ref}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"deleted": True, "model_ref": model_ref, "file_removed": False}
    assert (p3_env.root / rel).is_file()  # 注销只删除元数据，不删除磁盘文件
    assert client.get(f"/api/v1/models/{model_ref}", headers=headers).status_code == 404

    actions = {row[0] for row in db.execute(select(AuditLog.action).where(AuditLog.action.like("model.%"))).all()}
    assert {"model.scan", "model.register", "model.update", "model.delete"} <= actions


def test_model_register_security_validation(client, superuser, p3_env: P3Env):
    headers = auth_headers(superuser)
    rel, sha = p3_env.write_file("models/x.gguf", b"validation-payload")
    (p3_env.root / "models" / "bad-format.gguf").write_bytes(b"NOPE" + b"x" * 30)

    base = {"name": "Bad", "storage_ref": rel, "version": "1.0"}
    cases = [
        ({"storage_ref": "../escape.gguf"}, 422, "MODEL_PATH_TRAVERSAL"),
        ({"storage_ref": "C:/Windows/win.ini"}, 422, "MODEL_PATH_TRAVERSAL"),
        ({"storage_ref": "models\\x.gguf"}, 422, "MODEL_PATH_TRAVERSAL"),
        ({"storage_ref": "models/missing.gguf"}, 404, "MODEL_FILE_NOT_FOUND"),
        ({"storage_ref": "models/bad-format.gguf"}, 422, "MODEL_FORMAT_UNSUPPORTED"),
        ({"expected_sha256": "0" * 64}, 422, "MODEL_HASH_MISMATCH"),
        ({"expected_sha256": "zz"}, 422, None),
        ({"capabilities": ["teleport"]}, 422, "MODEL_CAPABILITY_INVALID"),
        ({"context_length": 17}, 422, None),
        ({"version": ""}, 422, None),
    ]
    for patch, expected_status, expected_code in cases:
        body = {**base, **patch}
        response = client.post("/api/v1/models", json=body, headers=headers)
        assert response.status_code == expected_status, (patch, response.status_code, response.text)
        if expected_code:
            assert detail_code(response) == expected_code, (patch, response.text)
        assert str(p3_env.root) not in response.text


# ---------------------------------------------------------------------------
# RBAC / 项目隔离
# ---------------------------------------------------------------------------


def test_rbac_and_project_isolation_for_models_and_instances(client, db, superuser, p3_env: P3Env):
    project_a = make_project(db, superuser)
    project_b = make_project(db, superuser)
    redteam_a = make_user(db)
    redteam_b = make_user(db)
    observer_a = make_user(db)
    blueteam_a = make_user(db)
    grant_membership(db, project_a, redteam_a, "redteam")
    grant_membership(db, project_b, redteam_b, "redteam")
    grant_membership(db, project_a, observer_a, "observer")
    grant_membership(db, project_a, blueteam_a, "blueteam")
    admin_h = auth_headers(superuser)
    rt_a_h = auth_headers(redteam_a)
    rt_b_h = auth_headers(redteam_b)
    obs_a_h = auth_headers(observer_a)
    bt_a_h = auth_headers(blueteam_a)

    global_model, _rel_g, _ = register(client, admin_h, p3_env, name="Global-Model")
    model_a, _rel_a, _ = register(client, admin_h, p3_env, name="ProjectA-Model", project_ref=project_a.campaign_id)
    model_b, _rel_b, _ = register(client, admin_h, p3_env, name="ProjectB-Model", project_ref=project_b.campaign_id)
    assert model_a["project_ref"] == project_a.campaign_id
    assert model_b["project_ref"] == project_b.campaign_id

    # 读可见性：observer_a 看到 GLOBAL + 本项目，看不到 project_b；跨项目详情 404
    see = client.get("/api/v1/models", headers=obs_a_h)
    assert see.status_code == 200
    refs = {m["model_ref"] for m in see.json()["items"]}
    assert global_model["model_ref"] in refs and model_a["model_ref"] in refs
    assert model_b["model_ref"] not in refs
    assert client.get(f"/api/v1/models/{model_b['model_ref']}", headers=obs_a_h).status_code == 404
    assert client.get(f"/api/v1/models/{model_b['model_ref']}/versions", headers=obs_a_h).status_code == 404
    assert client.get(f"/api/v1/models/{model_a['model_ref']}", headers=obs_a_h).status_code == 200
    assert client.get(f"/api/v1/models/{model_a['model_ref']}", headers=rt_b_h).status_code == 404
    assert client.get("/api/v1/models/overview", headers=obs_a_h).status_code == 200
    assert client.get("/api/v1/models/runtime/status", headers=obs_a_h).status_code == 200

    # 观察方只读：任何写/管理/执行均 403（中间件）
    for path, body in (
        ("/api/v1/models/scan", None),
        ("/api/v1/models", {"name": "X", "storage_ref": _rel_a}),
        (f"/api/v1/models/{model_a['model_ref']}/instances", {}),
    ):
        response = client.post(path, json=body, headers=obs_a_h) if body is not None else client.post(path, headers=obs_a_h)
        assert response.status_code == 403, (path, response.status_code, response.text)
    assert client.patch(f"/api/v1/models/{model_a['model_ref']}", json={"name": "Hack"}, headers=obs_a_h).status_code == 403
    assert client.delete(f"/api/v1/models/{model_a['model_ref']}", headers=obs_a_h).status_code == 403

    # redteam 无 model.manage：扫描 403，全局模型管理 403，项目私有模型管理 404（项目上下文统一 404）
    assert client.post("/api/v1/models/scan", headers=rt_a_h).status_code == 403
    assert client.patch(f"/api/v1/models/{global_model['model_ref']}", json={"name": "X"}, headers=rt_a_h).status_code == 403
    assert client.patch(f"/api/v1/models/{model_a['model_ref']}", json={"name": "X"}, headers=rt_a_h).status_code == 404
    rel_new, _ = p3_env.write_file("models/rt-new.gguf", b"rt-register")
    assert client.post("/api/v1/models", json={"name": "RT", "storage_ref": rel_new}, headers=rt_a_h).status_code == 403
    assert client.post(
        "/api/v1/models", json={"name": "RT", "storage_ref": rel_new, "project_ref": project_a.campaign_id}, headers=rt_a_h
    ).status_code == 404

    # redteam_a 在 project_a 上下文执行 GLOBAL 模型；不指定项目 -> 403；其他项目 -> 404
    no_ctx = create_instance(client, rt_a_h, global_model["model_ref"])
    assert no_ctx.status_code == 403, no_ctx.text
    cross = create_instance(client, rt_a_h, global_model["model_ref"], project_ref=project_b.campaign_id)
    assert cross.status_code == 404
    global_inst_a = create_instance(client, rt_a_h, global_model["model_ref"], project_ref=project_a.campaign_id)
    assert global_inst_a.status_code == 201, global_inst_a.text
    assert global_inst_a.json()["project_ref"] == project_a.campaign_id

    # 项目私有模型：project_a 成员可执行；project_b 成员 404
    inst_a = create_instance(client, rt_a_h, model_a["model_ref"])
    assert inst_a.status_code == 201, inst_a.text
    assert inst_a.json()["project_ref"] == project_a.campaign_id
    inst_b_cross = create_instance(client, rt_b_h, model_a["model_ref"])
    assert inst_b_cross.status_code == 404
    inst_b_cross2 = create_instance(client, rt_b_h, model_a["model_ref"], project_ref=project_a.campaign_id)
    assert inst_b_cross2.status_code == 404

    # 管理员创建 GLOBAL 上下文（project_ref=None）实例：非管理员不可见/不可操作
    global_ctx_inst = create_instance(client, admin_h, global_model["model_ref"])
    assert global_ctx_inst.status_code == 201
    gci_ref = global_ctx_inst.json()["instance_ref"]
    assert global_ctx_inst.json()["project_ref"] is None
    assert client.get(f"/api/v1/models/instances/{gci_ref}", headers=rt_a_h).status_code == 404
    assert client.post(f"/api/v1/models/instances/{gci_ref}/load", headers=rt_a_h).status_code == 404
    # redteam_a 可见本项目的两个实例（GLOBAL 模型项目 A 上下文实例 + 项目 A 私有模型实例）
    assert client.get("/api/v1/models/instances", headers=rt_a_h).json()["total"] == 2
    # 管理员可见全部三个实例（含 GLOBAL 上下文实例）
    assert client.get("/api/v1/models/instances", headers=admin_h).json()["total"] == 3

    # blueteam 有 model.read 与若干写权限，但没有 model.execute：创建实例走路由级 404
    assert client.get("/api/v1/models", headers=bt_a_h).status_code == 200
    bt_inst = create_instance(client, bt_a_h, model_a["model_ref"])
    assert bt_inst.status_code == 404
    assert client.get(f"/api/v1/models/instances/{inst_a.json()['instance_ref']}", headers=bt_a_h).status_code == 200

    # 响应中不包含进程身份令牌/模型绝对路径
    listing = client.get("/api/v1/models/instances", headers=rt_a_h)
    assert listing.status_code == 200
    assert "process_identity" not in listing.text
    assert str(p3_env.root) not in listing.text


# ---------------------------------------------------------------------------
# 实例生命周期
# ---------------------------------------------------------------------------


def test_instance_lifecycle_load_health_stop_and_failures(client, db, superuser, p3_env: P3Env):
    admin_h = auth_headers(superuser)
    model, _rel, _sha = register(client, admin_h, p3_env, name="Lifecycle-Model")
    resp = create_instance(client, admin_h, model["model_ref"], runtime_config={"context_length": 2048, "threads": 2})
    assert resp.status_code == 201, resp.text
    inst = resp.json()
    ref = inst["instance_ref"]
    assert ref.startswith("MDI-") and inst["status"] == "STOPPED" and inst["runtime"] == "llama.cpp"
    assert inst["runtime_config"] == {"context_length": 2048, "threads": 2, "gpu_layers": 0, "parallel": 1}

    # 创建实例参数白名单 / 越界
    bad_cfg = create_instance(client, admin_h, model["model_ref"], runtime_config={"executable": "x"})
    assert bad_cfg.status_code == 422
    bad_cfg2 = create_instance(client, admin_h, model["model_ref"], runtime_config={"context_length": 10})
    assert bad_cfg2.status_code == 422

    loaded = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert loaded.status_code == 200, loaded.text
    ldata = loaded.json()
    assert ldata["status"] == "READY"
    assert ldata["pid"] and ldata["port"] and ldata["host"] == "127.0.0.1"
    assert ldata["error_code"] is None
    assert "process_identity" not in loaded.text
    assert ldata["resource_summary"]["available"] is True

    # 重复加载 -> 409
    again = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert again.status_code == 409 and detail_code(again) == "INSTANCE_ALREADY_ACTIVE"

    # 实时状态（不信任 DB 缓存）：健康 -> READY/RUNNING
    status_resp = client.get(f"/api/v1/models/instances/{ref}/status", headers=admin_h)
    assert status_resp.status_code == 200, status_resp.text
    sdata = status_resp.json()
    assert sdata["live"]["alive"] is True and sdata["live"]["identity_matches"] is True and sdata["live"]["healthy"] is True
    assert sdata["effective_status"] == "READY"
    assert sdata["live_status"] == "RUNNING"

    # 进程崩溃：GET status 只读不改库但返回 effective_status=FAILED；POST health-check 持久化纠正
    p3_env.mock.crash_instance(ref, 137)
    status2 = client.get(f"/api/v1/models/instances/{ref}/status", headers=admin_h).json()
    assert status2["effective_status"] == "FAILED"
    assert status2["live"]["alive"] is False
    assert status2["status"] == "READY"  # 证明不信任 DB 字段：DB 仍未刷新
    checked = client.post(f"/api/v1/models/instances/{ref}/health-check", headers=admin_h)
    assert checked.status_code == 200, checked.text
    cdata = checked.json()
    assert cdata["status"] == "FAILED" and cdata["error_code"] == "PROCESS_EXITED"
    assert cdata["pid"] is None and cdata["port"] is None
    assert client.get(f"/api/v1/models/instances/{ref}", headers=admin_h).json()["status"] == "FAILED"

    # FAILED 可重新加载；运行中健康失败 -> UNHEALTHY；恢复 -> READY
    reloaded = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()["status"] == "READY"
    p3_env.mock.processes[ref].health_status = 503
    unhealthy = client.post(f"/api/v1/models/instances/{ref}/health-check", headers=admin_h).json()
    assert unhealthy["status"] == "UNHEALTHY" and unhealthy["error_code"] == "MODEL_LOADING"
    p3_env.mock.processes[ref].health_status = 200
    healthy2 = client.post(f"/api/v1/models/instances/{ref}/health-check", headers=admin_h).json()
    assert healthy2["status"] == "READY" and healthy2["error_code"] is None

    # 停止（幂等）
    stopped = client.post(f"/api/v1/models/instances/{ref}/stop", headers=admin_h)
    assert stopped.status_code == 200, stopped.text
    st = stopped.json()
    assert st["status"] == "STOPPED" and st["pid"] is None and st["port"] is None
    assert st["stop_result"]["stopped"] is True
    stopped2 = client.post(f"/api/v1/models/instances/{ref}/stop", headers=admin_h)
    assert stopped2.status_code == 200 and stopped2.json()["status"] == "STOPPED"
    assert p3_env.mock.processes[ref].alive is False

    # 启动失败：提前退出 -> FAILED + 错误码落库
    p3_env.mock.fail_start_code = "PROCESS_EXITED_EARLY"
    p3_env.mock.fail_start_message = "llama-server 在模型加载完成前异常退出"
    failed_load = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert failed_load.status_code == 409 and detail_code(failed_load) == "PROCESS_EXITED_EARLY"
    after_fail = client.get(f"/api/v1/models/instances/{ref}", headers=admin_h).json()
    assert after_fail["status"] == "FAILED" and after_fail["error_code"] == "PROCESS_EXITED_EARLY"
    assert str(p3_env.root) not in failed_load.text
    p3_env.mock.fail_start_code = None

    # 运行时不可用 -> 503，如实记录依赖缺失
    p3_env.mock.detection_status = "NOT_CONFIGURED"
    dep = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert dep.status_code == 503 and detail_code(dep) == "RUNTIME_NOT_CONFIGURED"
    dep_state = client.get(f"/api/v1/models/instances/{ref}", headers=admin_h).json()
    assert dep_state["status"] == "FAILED" and dep_state["error_code"] == "RUNTIME_NOT_CONFIGURED"
    p3_env.mock.detection_status = "READY"

    # 进程身份不匹配：不得杀“外来进程”，状态 FAILED/PID_IDENTITY_MISMATCH
    assert client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h).status_code == 200
    fake_proc = p3_env.mock.processes.pop(ref)
    p3_env.mock.make_foreign_pid(fake_proc.pid, "foreign-owner-token")
    mismatch = client.post(f"/api/v1/models/instances/{ref}/health-check", headers=admin_h)
    assert mismatch.status_code == 200, mismatch.text
    mm = mismatch.json()
    assert mm["status"] == "FAILED" and mm["error_code"] == "PID_IDENTITY_MISMATCH"
    assert p3_env.mock.foreign_processes.get(fake_proc.pid) == "foreign-owner-token"
    p3_env.mock.foreign_processes.pop(fake_proc.pid, None)

    # 端口耗尽 -> 409 PORT_RANGE_EXHAUSTED，实例 FAILED
    p3_env.mock._used_ports.update(range(18410, 18461))
    exhausted = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert exhausted.status_code == 409 and detail_code(exhausted) == "PORT_RANGE_EXHAUSTED"
    assert client.get(f"/api/v1/models/instances/{ref}", headers=admin_h).json()["status"] == "FAILED"
    p3_env.mock._used_ports.clear()

    # LOADING 状态重复加载冲突（模拟并发占位后的第二个请求）
    row = db.scalar(select(ModelInstances).where(ModelInstances.instance_ref == ref))
    row.status = "LOADING"
    db.commit()
    conflict = client.post(f"/api/v1/models/instances/{ref}/load", headers=admin_h)
    assert conflict.status_code == 409 and detail_code(conflict) == "INSTANCE_ALREADY_ACTIVE"
    row.status = "STOPPED"
    db.commit()


def test_instance_load_detects_tampered_model_file(client, db, superuser, p3_env: P3Env):
    admin_h = auth_headers(superuser)
    model, rel, _sha = register(client, admin_h, p3_env, name="Tamper-Model")
    inst = create_instance(client, admin_h, model["model_ref"]).json()
    (p3_env.root / rel).write_bytes(gguf_bytes(b"tampered-after-register"))
    loaded = client.post(f"/api/v1/models/instances/{inst['instance_ref']}/load", headers=admin_h)
    assert loaded.status_code == 409, loaded.text
    assert detail_code(loaded) == "MODEL_HASH_MISMATCH"
    assert str(p3_env.root) not in loaded.text
    after = client.get(f"/api/v1/models/instances/{inst['instance_ref']}", headers=admin_h).json()
    assert after["status"] == "FAILED" and after["error_code"] == "MODEL_HASH_MISMATCH"
    detail = client.get(f"/api/v1/models/{model['model_ref']}", headers=admin_h).json()
    assert detail["latest_version"]["file_status"] == "CORRUPT"
    assert detail["latest_version"]["status"] == "ERROR"
    assert detail["status"] == "ERROR"


# ---------------------------------------------------------------------------
# 推理测试记录 / 能力核验 / 项目隔离
# ---------------------------------------------------------------------------


def test_test_runs_success_failure_capabilities_and_isolation(client, db, superuser, p3_env: P3Env):
    project_a = make_project(db, superuser)
    project_b = make_project(db, superuser)
    redteam_a = make_user(db)
    redteam_b = make_user(db)
    observer_b = make_user(db)
    grant_membership(db, project_a, redteam_a, "redteam")
    grant_membership(db, project_b, redteam_b, "redteam")
    grant_membership(db, project_b, observer_b, "observer")
    admin_h = auth_headers(superuser)
    rt_a_h = auth_headers(redteam_a)
    rt_b_h = auth_headers(redteam_b)
    obs_b_h = auth_headers(observer_b)

    model, _rel, _ = register(client, admin_h, p3_env, name="Inference-Model", caps=["chat", "completion"])
    inst_resp = create_instance(client, rt_a_h, model["model_ref"], project_ref=project_a.campaign_id)
    assert inst_resp.status_code == 201, inst_resp.text
    inst = inst_resp.json()
    iid = inst["instance_ref"]

    # 无 READY 实例 -> 409，不创建记录
    not_ready = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs", json={"prompt": "hello", "instance_ref": iid}, headers=rt_a_h
    )
    assert not_ready.status_code == 409 and detail_code(not_ready) == "MODEL_INSTANCE_NOT_READY"

    assert client.post(f"/api/v1/models/instances/{iid}/load", headers=rt_a_h).status_code == 200

    # 成功推理：能力 chat 被真实记录标记 verified，completion 仍未验证；prompt 不落库/不回显
    prompt_text = "TOP-SECRET-PROMPT-MUST-NOT-BE-STORED"
    run_resp = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs",
        json={
            "instance_ref": iid,
            "prompt": prompt_text,
            "max_tokens": 32,
            "temperature": 0.1,
            "capability_key": "chat",
        },
        headers=rt_a_h,
    )
    assert run_resp.status_code == 201, run_resp.text
    run = run_resp.json()
    assert run["test_run_ref"].startswith("MTR-")
    assert run["status"] == "SUCCEEDED"
    assert run["instance_ref"] == iid
    assert run["latency_ms"] == 25
    assert run["first_token_latency_ms"] is None  # 非流式：如实未采集
    assert run["prompt_tokens"] == 4 and run["completion_tokens"] == 6
    assert run["tokens_per_second"] and run["tokens_per_second"] > 0
    assert run["result_summary"]["reply_preview"] == "mock inference result"
    assert prompt_text not in run_resp.text
    assert run["project_ref"] == project_a.campaign_id
    row = db.scalar(select(ModelTestRuns).where(ModelTestRuns.test_run_ref == run["test_run_ref"]))
    assert row is not None and prompt_text not in str(row.result_summary)

    detail = client.get(f"/api/v1/models/{model['model_ref']}", headers=rt_a_h).json()
    caps = {c["capability_key"]: c for c in detail["versions"][0]["capabilities"]}
    assert caps["chat"]["verified"] is True
    assert caps["chat"]["verification_ref"] == run["test_run_ref"]
    assert caps["completion"]["verified"] is False
    assert caps["completion"]["verification_ref"] is None

    # 未指定 instance_ref 时选择 READY 实例
    run2 = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs", json={"prompt": "auto select"}, headers=rt_a_h
    )
    assert run2.status_code == 201 and run2.json()["status"] == "SUCCEEDED"

    # 推理超时 -> 持久化 FAILED 记录；指定未验证能力不会被标记为 verified
    p3_env.mock.inference_mode = "timeout"
    failed = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs",
        json={"instance_ref": iid, "prompt": "timeout", "capability_key": "completion"},
        headers=rt_a_h,
    )
    assert failed.status_code == 201, failed.text
    fdata = failed.json()
    assert fdata["status"] == "FAILED" and fdata["error_code"] == "INFERENCE_TIMEOUT"
    assert fdata["first_token_latency_ms"] is None
    detail2 = client.get(f"/api/v1/models/{model['model_ref']}", headers=rt_a_h).json()
    caps2 = {c["capability_key"]: c for c in detail2["versions"][0]["capabilities"]}
    assert caps2["completion"]["verified"] is False
    p3_env.mock.inference_mode = "success"

    # 测试记录列表与项目隔离
    all_runs = client.get("/api/v1/models/test-runs", headers=admin_h)
    assert all_runs.status_code == 200 and all_runs.json()["total"] == 3
    a_runs = client.get("/api/v1/models/test-runs", headers=rt_a_h).json()
    assert a_runs["total"] == 3 and all(r["project_ref"] == project_a.campaign_id for r in a_runs["items"])
    assert client.get("/api/v1/models/test-runs", headers=rt_b_h).json()["total"] == 0
    assert client.get("/api/v1/models/capabilities", headers=obs_b_h).status_code == 200

    # 跨项目执行测试记录 -> 404（不泄露存在性）
    cross = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs", json={"instance_ref": iid, "prompt": "cross"}, headers=rt_b_h
    )
    assert cross.status_code == 404
    assert client.get(f"/api/v1/models/{model['model_ref']}/test-runs", headers=rt_b_h).status_code == 200
    assert client.get(f"/api/v1/models/{model['model_ref']}/test-runs", headers=rt_b_h).json()["total"] == 0

    # 项目私有模型的能力/详情对 project_b 不可见
    private_model, _r, _s = register(
        client, admin_h, p3_env, name="Private-A", project_ref=project_a.campaign_id, caps=["code"]
    )
    private_inst = create_instance(client, rt_a_h, private_model["model_ref"]).json()
    assert client.post(f"/api/v1/models/instances/{private_inst['instance_ref']}/load", headers=rt_a_h).status_code == 200
    private_run = client.post(
        f"/api/v1/models/{private_model['model_ref']}/test-runs",
        json={"prompt": "private capability", "capability_key": "code"},
        headers=rt_a_h,
    )
    assert private_run.status_code == 201 and private_run.json()["status"] == "SUCCEEDED"
    assert client.get(f"/api/v1/models/{private_model['model_ref']}", headers=obs_b_h).status_code == 404
    caps_b = client.get("/api/v1/models/capabilities", headers=obs_b_h).json()
    assert all(item["model_ref"] != private_model["model_ref"] for item in caps_b["items"])
    caps_a = client.get("/api/v1/models/capabilities", headers=rt_a_h).json()
    private_caps = [item for item in caps_a["items"] if item["model_ref"] == private_model["model_ref"]]
    assert private_caps and private_caps[0]["capability_key"] == "code" and private_caps[0]["verified"] is True

    # 测试记录请求校验
    bad = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs",
        json={"prompt": "x", "instance_ref": iid, "argv": ["--shell"]},
        headers=rt_a_h,
    )
    assert bad.status_code == 422
    bad_type = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs",
        json={"prompt": "x", "instance_ref": iid, "test_type": "embedding"},
        headers=rt_a_h,
    )
    assert bad_type.status_code == 422


# ---------------------------------------------------------------------------
# 启动恢复 / 总览 / Runtime 状态脱敏 / 删除约束
# ---------------------------------------------------------------------------


def test_startup_reconcile_and_instance_identity_safety(client, db, superuser, p3_env: P3Env):
    admin_h = auth_headers(superuser)
    model, _rel, _ = register(client, admin_h, p3_env, name="Recovery-Model")
    refs = []
    for _ in range(4):
        inst = create_instance(client, admin_h, model["model_ref"], project_ref=None).json()
        assert client.post(f"/api/v1/models/instances/{inst['instance_ref']}/load", headers=admin_h).status_code == 200
        refs.append(inst["instance_ref"])

    healthy_ref, crashed_ref, mismatch_ref, stopping_ref = refs
    p3_env.mock.crash_instance(crashed_ref, 139)
    mismatch_proc = p3_env.mock.processes.pop(mismatch_ref)
    p3_env.mock.make_foreign_pid(mismatch_proc.pid, "foreign-token-recovery")
    p3_env.mock.processes[stopping_ref].alive = False
    row = db.scalar(select(ModelInstances).where(ModelInstances.instance_ref == stopping_ref))
    row.status = "STOPPING"
    db.commit()

    result = model_service.reconcile_instances_on_startup(db)
    assert result["checked"] == 4 and result["changed"] == 3 and result["errors"] == []
    states = {i.instance_ref: i for i in db.scalars(select(ModelInstances).where(ModelInstances.instance_ref.in_(refs))).all()}
    assert states[healthy_ref].status == "READY"
    assert states[crashed_ref].status == "FAILED" and states[crashed_ref].error_code == "PROCESS_EXITED"
    assert states[crashed_ref].process_id is None
    assert states[mismatch_ref].status == "FAILED" and states[mismatch_ref].error_code == "PID_IDENTITY_MISMATCH"
    assert states[mismatch_ref].process_id is None
    # 身份不匹配时没有终止外部进程（Mock 中保留且未被 stop）
    assert p3_env.mock.foreign_processes.get(mismatch_proc.pid) == "foreign-token-recovery"
    assert states[stopping_ref].status == "STOPPED"


def test_overview_runtime_status_and_redaction(client, db, superuser, p3_env: P3Env):
    admin_h = auth_headers(superuser)
    project = make_project(db, superuser)
    before = client.get("/api/v1/models/overview", headers=admin_h)
    assert before.status_code == 200
    assert before.json()["total_models"] == 0
    assert before.json()["runtime"]["available"] is True
    assert before.json()["runtime_poc_status"] == "RUNTIME_NOT_TESTED"
    assert str(p3_env.root) not in before.text

    model, _rel, _ = register(client, admin_h, p3_env, name="Overview-Model")
    inst = create_instance(client, admin_h, model["model_ref"], project_ref=project.campaign_id).json()
    assert client.post(f"/api/v1/models/instances/{inst['instance_ref']}/load", headers=admin_h).status_code == 200
    run = client.post(
        f"/api/v1/models/{model['model_ref']}/test-runs",
        json={"prompt": "overview run", "capability_key": "chat"},
        headers=admin_h,
    )
    assert run.status_code == 201 and run.json()["status"] == "SUCCEEDED"

    overview = client.get("/api/v1/models/overview", headers=admin_h)
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["total_models"] == 1
    assert data["registered_models"] == 1
    assert data["available_models"] == 1
    assert data["running_instances"] == 1
    assert data["loaded_models"] == 1
    assert data["total_instances"] == 1
    assert data["total_test_runs"] == 1
    assert data["recent_test_runs"][0]["test_run_ref"] == run.json()["test_run_ref"]
    assert data["storage"]["available"] is True
    assert str(p3_env.root) not in overview.text

    runtime_status = client.get("/api/v1/models/runtime/status", headers=admin_h)
    assert runtime_status.status_code == 200
    rs = runtime_status.json()
    assert rs["runtime"] == "llama.cpp" and rs["status"] == "READY" and rs["available"] is True
    assert rs["executable_name"] == "llama-server"
    assert rs["host"] == "127.0.0.1" and rs["running_instances"] == 1
    assert rs["runtime_poc_status"] == "RUNTIME_NOT_TESTED"
    assert str(p3_env.root) not in runtime_status.text

    caps = client.get("/api/v1/models/runtime/capabilities", headers=admin_h)
    assert caps.status_code == 200
    cdata = caps.json()
    assert cdata["supported_formats"] == ["GGUF"]
    assert cdata["supported_inference_types"] == ["chat_completion"]
    assert str(p3_env.root) not in caps.text

    versions = client.get("/api/v1/models/versions", headers=admin_h)
    assert versions.status_code == 200 and versions.json()["total"] == 1
    assert versions.json()["items"][0]["model_ref"] == model["model_ref"]

    project_versions = client.get(f"/api/v1/models/{model['model_ref']}/versions", headers=admin_h)
    assert project_versions.status_code == 200 and project_versions.json()["total"] == 1
    project_instances = client.get(f"/api/v1/models/{model['model_ref']}/instances", headers=admin_h)
    assert project_instances.status_code == 200 and project_instances.json()["total"] == 1


def test_delete_model_blocked_by_instances_and_active_state(client, db, superuser, p3_env: P3Env):
    admin_h = auth_headers(superuser)
    model, _rel, _ = register(client, admin_h, p3_env, name="Delete-Guard")
    inst = create_instance(client, admin_h, model["model_ref"]).json()
    iid = inst["instance_ref"]
    # 未运行但已有实例引用 -> 409 MODEL_HAS_INSTANCES
    blocked = client.delete(f"/api/v1/models/{model['model_ref']}", headers=admin_h)
    assert blocked.status_code == 409 and detail_code(blocked) == "MODEL_HAS_INSTANCES"
    assert client.post(f"/api/v1/models/instances/{iid}/load", headers=admin_h).status_code == 200
    blocked_active = client.delete(f"/api/v1/models/{model['model_ref']}", headers=admin_h)
    assert blocked_active.status_code == 409 and detail_code(blocked_active) == "MODEL_IN_USE"
    assert client.post(f"/api/v1/models/instances/{iid}/stop", headers=admin_h).status_code == 200
    blocked_after_stop = client.delete(f"/api/v1/models/{model['model_ref']}", headers=admin_h)
    assert blocked_after_stop.status_code == 409 and detail_code(blocked_after_stop) == "MODEL_HAS_INSTANCES"


def test_unused_default_real_runtime_adapter_is_not_mocked_in_production(client, superuser, monkeypatch):
    """不替换 get_runtime_adapter 时，API 必须使用正式适配器并如实报告依赖缺失。"""
    from backend.domains.model_runtimes.registry import set_runtime_adapter_for_tests

    set_runtime_adapter_for_tests(None)
    response = client.get("/api/v1/models/runtime/status", headers=auth_headers(superuser))
    assert response.status_code == 200
    data = response.json()
    assert data["available"] is False
    assert data["status"] in ("NOT_CONFIGURED", "UNAVAILABLE")
    assert data["detail_code"] in ("RUNTIME_NOT_CONFIGURED", "RUNTIME_EXECUTABLE_NOT_FOUND")
    assert data["runtime_poc_status"] == "RUNTIME_NOT_TESTED"