"""TASK-PI-001 真实 HTTP 探针（副本库 + 真实 uvicorn + 真实 git 读取）

与 pytest 的区别：这里不是 TestClient，而是真的起一个 uvicorn 进程、走 TCP、
用 JWT 访问，数据库是**仓库根目录真实库的副本**，证据写到临时目录。

验证内容：
1. 项目 A 的成员能读 A 的档案 / 扫描历史 / 扫描明细；
2. 该成员不能写（没有 developer.center.project.manage）→ 404；
3. 超管能写档案并跑出一次真实静态扫描（含 git commit）；
4. 项目 A 的成员读 B 的档案 / 扫描历史 / 扫描明细（含把 B 的 scan_id 拼到 A 路径）→ 404；
5. 扫描结果落了 evidence_records 且证据文件真实存在、sha256 一致；
6. 项目业务监控接口对成员可用。

用法（仓库根目录）：
    python scripts/audit/probe_pi001_api.py
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE_DB = REPO / "test_database.db"
PORT = 8011
BASE = f"http://127.0.0.1:{PORT}/api/v1"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))


def wait_port(port: int, timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def request(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw.decode("utf-8", "ignore")
        return exc.code, payload


def main() -> int:
    if not SOURCE_DB.exists():
        print(f"缺少真实库副本源：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="pi001-probe-"))
    db_copy = workdir / "test_database.pi001probe.db"
    evidence_dir = workdir / "evidence"
    shutil.copy2(SOURCE_DB, db_copy)

    # --- 准备副本库里的项目与成员（只动副本） ---
    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    try:
        project_a = con.execute("SELECT id, campaign_id, name FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        if project_a is None:
            print("副本库里没有项目，无法验证")
            return 2
        super_row = con.execute(
            "SELECT id, username FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1"
        ).fetchone()
        if super_row is None:
            print("副本库里没有超级管理员")
            return 2

        def ensure_user(username: str) -> str:
            row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if row:
                return row["id"]
            uid = str(uuid.uuid4())
            con.execute(
                "INSERT INTO users (id, username, email, password_hash, is_superuser, is_active, role, permissions, date_joined)"
                " VALUES (?,?,?,?,0,1,'operator','[]',datetime('now'))",
                (uid, username, f"{username}@probe.local", "x"),
            )
            return uid

        member_id = ensure_user("pi001-probe-member")
        outsider_id = ensure_user("pi001-probe-outsider")
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam'").fetchone()
        if role_red is None:
            print("缺少 redteam 角色种子")
            return 2
        existing = con.execute(
            "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=?",
            (project_a["id"], member_id),
        ).fetchone()
        if existing is None:
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, created_at, updated_at)"
                " VALUES (?,?,?,?,1,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), project_a["id"], member_id, role_red["id"]),
            )
        # 第二个项目 B（本探针自建，只在副本库里）
        project_b = con.execute(
            "SELECT id, campaign_id FROM test_campaigns WHERE id != ? LIMIT 1", (project_a["id"],)
        ).fetchone()
        if project_b is None:
            pid = str(uuid.uuid4())
            code = f"PRJ-PI001-B-{uuid.uuid4().hex[:6].upper()}"
            con.execute(
                "INSERT INTO test_campaigns (id, campaign_id, name, description, scope, status, created_by, created_at)"
                " VALUES (?,?,?,?,?,'planned',?,datetime('now'))",
                (pid, code, "PI-001 隔离探针项目 B", "副本库自建，仅用于跨项目隔离验证", "{}", super_row["id"]),
            )
            project_b = {"id": pid, "campaign_id": code}
        con.commit()
        project_a_id = project_a["id"]
        project_a_code = project_a["campaign_id"]
        project_b_id = project_b["id"] if isinstance(project_b, sqlite3.Row) else project_b["id"]
        project_b_code = project_b["campaign_id"] if isinstance(project_b, sqlite3.Row) else project_b["campaign_id"]
        super_id = super_row["id"]
        super_name = super_row["username"]
    finally:
        con.close()

    print(f"副本库：{db_copy}")
    print(f"项目 A：{project_a_code} ({project_a_id}) / 项目 B：{project_b_code} ({project_b_id})")

    # --- 用真实 token 工具签发 JWT ---
    os.environ["DATABASE_URL"] = f"sqlite:///{db_copy.as_posix()}"
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "pi001-probe-secret-" + "z" * 40)
    sys.path.insert(0, str(REPO))
    from backend.core.security import create_access_token  # noqa: E402

    tokens = {
        "super": create_access_token(subject=super_id),
        "member": create_access_token(subject=member_id),
        "outsider": create_access_token(subject=outsider_id),
    }

    # --- 起真实 uvicorn ---
    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_port(PORT, 90):
            print("uvicorn 启动失败，日志：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2

        repo_path = str(REPO)
        # 1) 成员读 A 档案
        status, body = request("GET", f"/projects/{project_a_id}/profile", tokens["member"])
        check("成员读 A 档案 = 200", status == 200, {"status": status, "exists": (body or {}).get("exists")})
        check(
            "档案响应带能力清单（未实现显式标注）",
            status == 200 and len(((body or {}).get("capabilities") or {}).get("not_implemented") or []) == 6,
            [(i.get("key"), i.get("status")) for i in (((body or {}).get("capabilities") or {}).get("not_implemented") or [])],
        )

        # 2) 成员写 → 404
        status, _ = request("PUT", f"/projects/{project_a_id}/profile", tokens["member"], {"source_kind": "local_repo", "repo_path": repo_path})
        check("成员写 A 档案被拒（404，无管理码）", status == 404, status)
        status, _ = request("POST", f"/projects/{project_a_id}/source-scans", tokens["member"], {})
        check("成员触发扫描被拒（404，无管理码）", status == 404, status)

        # 3) 超管写 A 档案
        status, body = request(
            "PUT",
            f"/projects/{project_a_id}/profile",
            tokens["super"],
            {"source_kind": "local_repo", "repo_path": repo_path, "branch": "main", "credential_ref": "vault://probe/git-readonly"},
        )
        check("超管写 A 档案 = 200", status == 200, {"status": status, "profile_status": (body or {}).get("profile_status")})
        check("响应不回显凭据引用值", status == 200 and "credential_ref" not in (body or {}), sorted((body or {}).keys())[:8])

        # 4) 超管跑真实静态扫描（读本仓库）
        status, scan_a = request("POST", f"/projects/{project_a_id}/source-scans", tokens["super"], {"trigger": "manual"})
        ok_scan = status == 201 and (scan_a or {}).get("status") == "SUCCEEDED"
        check("真实静态扫描 SUCCEEDED", ok_scan, {"status": status, "scan": (scan_a or {}).get("status"), "err": (scan_a or {}).get("error")})
        check(
            "扫描读到真实 commit 与文件数",
            bool((scan_a or {}).get("commit_sha")) and ((scan_a or {}).get("file_total") or 0) > 0,
            {"commit": (scan_a or {}).get("commit_sha"), "files": (scan_a or {}).get("file_total")},
        )
        check("扫描识别出技术栈", bool((scan_a or {}).get("build_hint") or (scan_a or {}).get("entrypoints")), (scan_a or {}).get("entrypoints"))

        # 5) 成员读 A 的扫描明细
        status, detail = request("GET", f"/projects/{project_a_id}/source-scans/{(scan_a or {}).get('scan_id')}", tokens["member"])
        check("成员读 A 扫描明细 = 200", status == 200 and (detail or {}).get("scan_id") == (scan_a or {}).get("scan_id"), status)

        # 6) 项目 B：超管建档 + 扫描（B 指向一个空目录，git 不可用但静态扫描仍成功）
        empty_repo = workdir / "repo-b"
        (empty_repo / "src").mkdir(parents=True, exist_ok=True)
        (empty_repo / "package.json").write_text('{"name":"b","dependencies":{"express":"^4"}}', encoding="utf-8")
        (empty_repo / "src" / "index.js").write_text("module.exports = 1\n", encoding="utf-8")
        status, _ = request("PUT", f"/projects/{project_b_id}/profile", tokens["super"], {"source_kind": "local_repo", "repo_path": str(empty_repo)})
        check("超管写 B 档案 = 200", status == 200, status)
        status, scan_b = request("POST", f"/projects/{project_b_id}/source-scans", tokens["super"], {})
        check("B 扫描 SUCCEEDED", status == 201 and (scan_b or {}).get("status") == "SUCCEEDED", (scan_b or {}).get("status"))

        # 7) 跨项目隔离：A 成员读 B 的一切 → 404
        for label, path in (
            ("B 档案", f"/projects/{project_b_id}/profile"),
            ("B 档案（按业务编号）", f"/projects/{project_b_code}/profile"),
            ("B 扫描历史", f"/projects/{project_b_id}/source-scans"),
            ("B 扫描明细", f"/projects/{project_b_id}/source-scans/{(scan_b or {}).get('scan_id')}"),
        ):
            status, _ = request("GET", path, tokens["member"])
            check(f"A 成员读 {label} = 404", status == 404, status)

        status, _ = request("GET", f"/projects/{project_a_id}/source-scans/{(scan_b or {}).get('scan_id')}", tokens["member"])
        check("把 B 的 scan_id 拼到 A 路径 = 404", status == 404, status)

        status, _ = request("GET", f"/projects/{project_b_id}/profile", tokens["outsider"])
        check("无成员关系的用户读 B 档案 = 404", status == 404, status)

        # 8) 项目业务监控对成员可用（不泄露全局系统监控）
        status, overview = request("GET", f"/developer-center/project/overview?campaign_id={project_a_code}", tokens["member"])
        check("成员读 A 项目业务监控 = 200", status == 200 and (overview or {}).get("scope") == "project", status)
        status, _ = request("GET", "/developer-center/overview", tokens["member"])
        check("成员读全局系统监控被拒（403/404）", status in (403, 404), status)

        # 9) 证据落盘与哈希一致
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute(
                "SELECT evidence_id, file_hash, storage_path, data_type FROM evidence_records WHERE evidence_id=?",
                ((scan_a or {}).get("evidence_id"),),
            ).fetchone()
            profile_row = con.execute(
                "SELECT project_id, source_kind, repo_path, profile_status, last_scan_id FROM project_profiles WHERE project_id=?",
                (project_a_id,),
            ).fetchone()
            scan_row = con.execute(
                "SELECT scan_id, status, commit_sha, file_total FROM project_source_scans WHERE scan_id=?",
                ((scan_a or {}).get("scan_id"),),
            ).fetchone()
        finally:
            con.close()
        if row is None:
            check("扫描写入 evidence_records", False, None)
        else:
            import hashlib

            file_path = evidence_dir / row["storage_path"]
            digest = hashlib.sha256(file_path.read_bytes()).hexdigest() if file_path.exists() else None
            check(
                "证据文件落盘 + sha256 一致",
                file_path.exists() and digest == row["file_hash"],
                {"path": str(file_path), "hash_match": digest == row["file_hash"], "data_type": row["data_type"]},
            )
        check(
            "档案表回填 commit / 最近扫描",
            profile_row is not None and profile_row["profile_status"] == "scanned" and profile_row["last_scan_id"] == (scan_a or {}).get("scan_id"),
            dict(profile_row) if profile_row else None,
        )
        check(
            "扫描记录表落库",
            scan_row is not None and scan_row["status"] == "SUCCEEDED",
            dict(scan_row) if scan_row else None,
        )

        # 10) 管理员能看到成员关系（真实成员管理页数据源）
        status, body = request("GET", f"/admin/members?campaign_id={project_a_id}", tokens["super"])
        usernames = [item.get("username") for item in ((body or {}).get("items") or [])]
        check("超管读成员列表含探针成员", status == 200 and "pi001-probe-member" in usernames, usernames)
        status, _ = request("GET", f"/admin/members?campaign_id={project_a_id}", tokens["member"])
        check("普通成员读成员管理接口被拒", status in (403, 404), status)

        # 11) 登录后前端可用的身份接口
        status, me = request("GET", "/auth/me", tokens["super"])
        check("超管 /auth/me 正常", status == 200 and (me or {}).get("username") == super_name, (me or {}).get("username"))

    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    passed = sum(1 for c in CHECKS if c["ok"])
    failed = [c["name"] for c in CHECKS if not c["ok"]]
    print()
    print(json.dumps({"total": len(CHECKS), "passed": passed, "failed": failed, "workdir": str(workdir)}, ensure_ascii=False))
    print("RESULT " + ("PASS" if not failed else "FAIL"))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
