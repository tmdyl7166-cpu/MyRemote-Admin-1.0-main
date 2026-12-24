"""验收矩阵解析与真实完成度计算。"""

import pytest

from server.services import progress


def test_parse_and_score(tmp_path, matrix_file):
    data = progress.parse_matrix(matrix_file)
    assert data["totals"]["features"] == 6
    by_key = {s["key"]: s for s in data["subsystems"]}
    attack = by_key["attack_simulation"]
    # 0.8 (TESTED) + 1.0 (VERIFIED) + 0.0 => 1.8/3 = 60.0
    assert attack["total"] == 3
    assert attack["done"] == 2
    assert attack["percent"] == pytest.approx(60.0)

    tool = by_key["tool_registry"]
    # 0.0 (BLOCKED) + 0.6 (仅后端实现) => 30.0
    assert tool["percent"] == pytest.approx(30.0)

    defense = by_key["defense_intelligence"]
    assert defense["percent"] == pytest.approx(35.0)

    # 总体 (1.8 + 0.6 + 0.35) / 6 = 45.83
    assert data["overall"] == pytest.approx(45.8, abs=0.1)
    assert data["warnings"] == []


def test_invalid_status_is_reported_not_silently_counted(tmp_path):
    path = tmp_path / "bad.md"
    path.write_text(
        "| ID | 子系统 | 功能 | 前端 | 后端 | 数据库 | 测试 | 验收 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| X-1 | Attack Simulation | 坏状态 | DONE | TESTED | TESTED | TESTED | TESTED |\n"
        "| X-2 | Attack Simulation | 好状态 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED |\n",
        encoding="utf-8",
    )
    data = progress.parse_matrix(path)
    assert data["totals"]["features"] == 1
    assert any("状态非法" in w for w in data["warnings"])


def test_missing_matrix_raises(tmp_path):
    with pytest.raises(progress.MatrixError):
        progress.parse_matrix(tmp_path / "nope.md")


def test_matrix_endpoint_and_gaps(client):
    progress_resp = client.get("/api/progress").json()
    assert progress_resp["overall"] > 0
    assert len(progress_resp["subsystems"]) == 9

    rows = client.get("/api/matrix").json()
    assert rows["count"] == 6

    gaps = client.get("/api/gaps").json()
    assert gaps["summary"] == {"total": 6, "verified": 1, "partial": 3, "not_started": 2, "blocked": 1}


def test_real_repo_matrix_is_parseable():
    """真实仓库的 FEATURE_ACCEPTANCE_MATRIX.md 必须可解析（防止矩阵写坏导致页面静默 0%）。"""
    from pathlib import Path

    from server import config

    path = Path(config.DEFAULT_MATRIX)
    if not path.exists():
        pytest.skip("真实矩阵不存在")
    data = progress.parse_matrix(path)
    assert data["totals"]["features"] >= 40
    assert 0 < data["overall"] < 100
    assert not data["warnings"], data["warnings"]
