import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

DM_ROOT = Path(__file__).resolve().parent.parent
if str(DM_ROOT) not in sys.path:
    sys.path.insert(0, str(DM_ROOT))

os.environ.setdefault("MONITOR_PROJECT", "MyRemote-Admin-1.0")

SAMPLE_MATRIX = """# 测试用矩阵

| ID | 子系统 | 功能名称 | 前端 | 后端 | 数据库 | 测试 | 验收 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AS-01 | Attack Simulation | 已完成能力 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | a |
| AS-02 | Attack Simulation | 已验收能力 | IMPLEMENTED | TESTED | TESTED | TESTED | VERIFIED | b |
| AS-03 | Attack Simulation | 未开始能力 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | c |
| TR-01 | Tool Registry | 阻塞能力 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | BLOCKED | d |
| TR-02 | Tool Registry | 仅后端实现 | NOT_IMPLEMENTED | IMPLEMENTED | IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | e |
| DI-01 | Defense Intelligence | 占位页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | f |
"""


@pytest.fixture()
def matrix_file(tmp_path: Path) -> Path:
    path = tmp_path / "FEATURE_ACCEPTANCE_MATRIX.md"
    path.write_text(SAMPLE_MATRIX, encoding="utf-8")
    return path


@pytest.fixture()
def app(tmp_path: Path, matrix_file: Path):
    from server.main import create_app

    return create_app(db_file=str(tmp_path / "monitor.db"), matrix_path=str(matrix_file))


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "monitor.db"
