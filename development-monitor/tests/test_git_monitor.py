"""Git 只读采集：非仓库降级、真实仓库读取、提交事件去重。"""

import shutil
import subprocess
from pathlib import Path

import pytest

from agent.git_monitor import collect

GIT = shutil.which("git")


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=str(root),
        check=True,
        capture_output=True,
        text=True,
    )


def test_non_repo_is_reported_honestly(tmp_path):
    snap = collect(tmp_path)
    assert snap["is_repo"] is False
    assert "未检测到 Git 仓库" in snap["detail"]
    assert snap["commit_short"] == ""


@pytest.mark.skipif(GIT is None, reason="本机无 git")
def test_real_repo_collect(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "init project")
    snap = collect(tmp_path)
    assert snap["is_repo"] is True
    assert snap["branch"] in {"master", "main"}
    assert len(snap["commit_short"]) >= 7
    assert snap["commit_subject"] == "init project"
    assert snap["dirty_count"] == 0

    (tmp_path / "b.txt").write_text("dirty", encoding="utf-8")
    snap2 = collect(tmp_path)
    assert snap2["dirty_count"] == 1
    assert any(f.endswith("b.txt") for f in snap2["dirty_files"])


def test_git_endpoint_emits_commit_once(client):
    base = {"is_repo": True, "branch": "main", "dirty_count": 0, "dirty_files": []}
    first = client.post("/api/git", json={**base, "commit_short": "aaa1111", "commit_subject": "feat: 监控后端"}).json()
    assert len(first["events"]) == 1
    assert first["events"][0]["type"] == "commit"

    same = client.post("/api/git", json={**base, "commit_short": "aaa1111", "commit_subject": "feat: 监控后端"}).json()
    assert same["events"] == []

    moved = client.post("/api/git", json={**base, "dirty_count": 2, "dirty_files": ["a.py", "b.py"]}).json()
    assert [e["type"] for e in moved["events"]] == ["working_tree"]

    second = client.post(
        "/api/git",
        json={**base, "dirty_count": 2, "dirty_files": ["a.py", "b.py"], "commit_short": "bbb2222", "commit_subject": "test: 补测试"},
    ).json()
    assert [e["type"] for e in second["events"]] == ["commit"]

    data = client.get("/api/git").json()
    assert data["snapshot"]["commit_short"] == "bbb2222"
    assert len(data["commits"]) == 2


def test_git_endpoint_non_repo_has_no_commit_events(client):
    resp = client.post("/api/git", json={"is_repo": False, "detail": "未检测到 Git 仓库（工作区缺少 .git 目录）"}).json()
    assert resp["events"] == []
    assert resp["snapshot"]["is_repo"] is False
