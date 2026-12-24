"""事件与状态的统一入口。

监控服务只做两件事：
1. 把外部上报（Agent / 开发 AI / 测试采集器）落成不可变事件；
2. 维护少量"当前状态"投影（AI 当前任务、最新测试、Git 快照、问题中心），
   让前端一次请求就能渲染，而不需要自己聚合历史。
"""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..db import Database, now_iso, row_to_event
from . import redaction

SEVERITIES = {"debug", "info", "success", "warning", "error", "critical"}
TASK_ACTIVE = ("running", "blocked")
TASK_STATUSES = {"running", "blocked", "completed", "failed", "cancelled"}


class Store:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ 事件
    def record_event(
        self,
        *,
        category: str,
        type: str,
        title: str,
        message: str = "",
        severity: str = "info",
        source: str = "api",
        payload: Optional[Dict[str, Any]] = None,
        task_id: Optional[str] = None,
        event_id: Optional[str] = None,
        ts: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        clean_payload, hits = redaction.sanitize_payload(payload or {})
        if hits:
            clean_payload["_redactions"] = hits
        event = {
            "event_id": event_id or f"EVT-{uuid.uuid4().hex[:16]}",
            "ts": ts or now_iso(),
            "received_at": now_iso(),
            "category": category,
            "type": type,
            "severity": severity if severity in SEVERITIES else "info",
            "source": source,
            "title": redaction.sanitize_text(title) or "(untitled)",
            "message": redaction.sanitize_text(message) or "",
            "payload": clean_payload,
            "task_id": task_id,
        }
        return self.db.insert_event(event)

    def list_events(self, **kwargs) -> List[Dict[str, Any]]:
        return self.db.list_events(**kwargs)

    def last_event_id(self) -> int:
        return self.db.last_event_id()

    # --------------------------------------------------------------- AI 任务
    def upsert_ai_task(self, data: Dict[str, Any]) -> Dict[str, Any]:
        task_id = str(data.get("task_id") or f"TASK-{uuid.uuid4().hex[:10]}")
        status = str(data.get("status") or "running").lower()
        if status not in TASK_STATUSES:
            status = "running"
        ts = now_iso()
        existing = self.db.query_one("SELECT * FROM ai_tasks WHERE task_id = ?", (task_id,))
        blocked = redaction.sanitize_text(str(data.get("blocked_reason") or ""))
        verification = redaction.sanitize_text(str(data.get("verification") or ""))
        description = redaction.sanitize_text(str(data.get("description") or ""))
        payload, _ = redaction.sanitize_payload(data.get("payload") or {})
        finished = ts if status in {"completed", "failed", "cancelled"} else None
        if existing is None:
            self.db.execute(
                """INSERT INTO ai_tasks
                   (task_id, name, phase, description, status, blocked_reason,
                    verification, started_at, updated_at, finished_at, payload)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    task_id,
                    redaction.sanitize_text(str(data.get("name") or "未命名任务")),
                    redaction.sanitize_text(str(data.get("phase") or "")),
                    description,
                    status,
                    blocked,
                    verification,
                    str(data.get("started_at") or ts),
                    ts,
                    finished,
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
        else:
            self.db.execute(
                """UPDATE ai_tasks SET name=?, phase=?, description=?, status=?,
                   blocked_reason=?, verification=?, updated_at=?, finished_at=?,
                   payload=? WHERE task_id=?""",
                (
                    redaction.sanitize_text(str(data.get("name") or existing["name"])),
                    redaction.sanitize_text(str(data.get("phase") or existing["phase"])),
                    description or existing["description"],
                    status,
                    blocked or existing["blocked_reason"],
                    verification or existing["verification"],
                    ts,
                    finished or existing["finished_at"],
                    json.dumps(payload, ensure_ascii=False),
                    task_id,
                ),
            )
        row = self.db.query_one("SELECT * FROM ai_tasks WHERE task_id = ?", (task_id,))
        return _row_task(row)

    def current_ai_task(self) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM ai_tasks WHERE status IN ('running','blocked') ORDER BY updated_at DESC, id DESC LIMIT 1"
        )
        return _row_task(row) if row else None

    def list_ai_tasks(self, limit: int = 20, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status:
            rows = self.db.query(
                "SELECT * FROM ai_tasks WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                (status, limit),
            )
        else:
            rows = self.db.query("SELECT * FROM ai_tasks ORDER BY updated_at DESC LIMIT ?", (limit,))
        return [_row_task(r) for r in rows]

    def ai_task_stats(self) -> Dict[str, int]:
        rows = self.db.query("SELECT status, COUNT(*) AS n FROM ai_tasks GROUP BY status")
        stats = {r["status"]: int(r["n"]) for r in rows}
        for key in ("running", "blocked", "completed", "failed"):
            stats.setdefault(key, 0)
        stats["total"] = sum(v for k, v in stats.items() if k != "total")
        return stats

    # ----------------------------------------------------------------- 测试
    def add_test_run(self, data: Dict[str, Any]) -> Dict[str, Any]:
        suite = str(data.get("suite") or "unknown")
        failures = data.get("failures") or []
        if not isinstance(failures, list):
            failures = [{"name": str(failures)}]
        clean_failures, _ = redaction.sanitize_payload({"items": failures})
        failures = clean_failures.get("items", [])
        passed = int(data.get("passed") or 0)
        failed = int(data.get("failed") or 0)
        skipped = int(data.get("skipped") or 0)
        status = str(data.get("status") or ("passed" if failed == 0 and passed > 0 else "failed"))
        run_id = str(data.get("run_id") or f"RUN-{uuid.uuid4().hex[:12]}")
        finished = str(data.get("finished_at") or now_iso())
        self.db.execute(
            """INSERT OR REPLACE INTO test_runs
               (run_id, suite, status, passed, failed, skipped, duration_s,
                command, report_path, failures, finished_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                run_id,
                suite,
                status,
                passed,
                failed,
                skipped,
                data.get("duration_s"),
                str(data.get("command") or ""),
                str(data.get("report_path") or ""),
                json.dumps(failures, ensure_ascii=False),
                finished,
            ),
        )
        self._sync_test_issues(suite, failures, finished)
        row = self.db.query_one("SELECT * FROM test_runs WHERE run_id = ?", (run_id,))
        return _row_test(row)

    def _sync_test_issues(self, suite: str, failures: List[Dict[str, Any]], ts: str) -> None:
        seen = set()
        for failure in failures:
            node = str(failure.get("name") or failure.get("node") or "unknown")
            fp = f"test:{suite}:{node}"
            seen.add(fp)
            detail = str(failure.get("detail") or failure.get("message") or "")
            self.ensure_issue(fp, f"[{suite}] {node} 失败", "test_failure", detail)
        for issue in self.db.query("SELECT * FROM issues WHERE status='open' AND fingerprint LIKE ?", (f"test:{suite}:%",)):
            if issue["fingerprint"] not in seen:
                self.resolve_issue(issue["fingerprint"])

    def latest_test_runs(self) -> List[Dict[str, Any]]:
        rows = self.db.query(
            """SELECT r.* FROM test_runs r
               JOIN (SELECT suite, MAX(id) AS m FROM test_runs GROUP BY suite) x
                 ON r.suite = x.suite AND r.id = x.m
               ORDER BY r.suite"""
        )
        return [_row_test(r) for r in rows]

    def test_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [_row_test(r) for r in self.db.query("SELECT * FROM test_runs ORDER BY id DESC LIMIT ?", (limit,))]

    def test_summary(self) -> Dict[str, int]:
        latest = self.latest_test_runs()
        return {
            "suites": len(latest),
            "passed": sum(r["passed"] for r in latest),
            "failed": sum(r["failed"] for r in latest),
            "skipped": sum(r["skipped"] for r in latest),
        }

    # ------------------------------------------------------------------- Git
    def set_git_snapshot(self, data: Dict[str, Any]) -> Dict[str, Any]:
        dirty = data.get("dirty_files") or []
        if not isinstance(dirty, list):
            dirty = [str(dirty)]
        self.db.execute(
            """INSERT INTO git_snapshots
               (captured_at, is_repo, branch, commit_short, commit_subject,
                commit_time, dirty_count, dirty_files, detail)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                str(data.get("captured_at") or now_iso()),
                1 if data.get("is_repo") else 0,
                str(data.get("branch") or ""),
                str(data.get("commit_short") or ""),
                redaction.sanitize_text(str(data.get("commit_subject") or "")) or "",
                str(data.get("commit_time") or ""),
                int(data.get("dirty_count") or len(dirty)),
                json.dumps([redaction.sanitize_text(str(d)) for d in dirty[:200]], ensure_ascii=False),
                redaction.sanitize_text(str(data.get("detail") or "")) or "",
            ),
        )
        row = self.db.query_one("SELECT * FROM git_snapshots ORDER BY id DESC LIMIT 1")
        return _row_git(row)

    def git_snapshot(self) -> Optional[Dict[str, Any]]:
        row = self.db.query_one("SELECT * FROM git_snapshots ORDER BY id DESC LIMIT 1")
        return _row_git(row) if row else None

    def commit_history(self, limit: int = 15) -> List[Dict[str, Any]]:
        """从事件流里还原提交历史（只要 commit 事件）。"""
        rows = self.db.query(
            "SELECT * FROM events WHERE category='git' AND type='commit' ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [row_to_event(r) for r in rows]

    # ------------------------------------------------------------- 问题中心
    def ensure_issue(self, fingerprint: str, title: str, category: str, detail: str = "") -> Dict[str, Any]:
        ts = now_iso()
        row = self.db.query_one("SELECT * FROM issues WHERE fingerprint = ?", (fingerprint,))
        if row is None:
            self.db.execute(
                """INSERT INTO issues (fingerprint, title, category, detail, status, first_seen, last_seen)
                   VALUES (?,?,?,?, 'open', ?, ?)""",
                (
                    fingerprint,
                    redaction.sanitize_text(title),
                    category,
                    redaction.sanitize_text(detail) or "",
                    ts,
                    ts,
                ),
            )
        else:
            self.db.execute(
                """UPDATE issues SET title=?, detail=?, status='open', last_seen=?, resolved_at=NULL
                   WHERE fingerprint=?""",
                (
                    redaction.sanitize_text(title),
                    redaction.sanitize_text(detail) or row["detail"],
                    ts,
                    fingerprint,
                ),
            )
        return _row_issue(self.db.query_one("SELECT * FROM issues WHERE fingerprint = ?", (fingerprint,)))

    def resolve_issue(self, fingerprint: str) -> None:
        self.db.execute(
            "UPDATE issues SET status='fixed', resolved_at=?, last_seen=? WHERE fingerprint=? AND status='open'",
            (now_iso(), now_iso(), fingerprint),
        )

    def list_issues(self, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        if status:
            rows = self.db.query(
                "SELECT * FROM issues WHERE status=? ORDER BY last_seen DESC LIMIT ?", (status, limit)
            )
        else:
            rows = self.db.query("SELECT * FROM issues ORDER BY last_seen DESC LIMIT ?", (limit,))
        return [_row_issue(r) for r in rows]

    def issue_summary(self) -> Dict[str, int]:
        rows = self.db.query("SELECT status, COUNT(*) AS n FROM issues GROUP BY status")
        stats = {r["status"]: int(r["n"]) for r in rows}
        stats.setdefault("open", 0)
        stats.setdefault("fixed", 0)
        stats["total"] = stats["open"] + stats["fixed"]
        return stats

    # ---------------------------------------------------------------- 统计
    def event_counts(self) -> Dict[str, int]:
        return self.db.event_counts()

    def latest_activity_ts(self) -> Optional[str]:
        row = self.db.query_one("SELECT MAX(ts) AS m FROM events")
        return row["m"] if row and row["m"] else None


# --------------------------------------------------------------------- 映射
def _row_task(row) -> Dict[str, Any]:
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        payload = {}
    return {
        "task_id": row["task_id"],
        "name": row["name"],
        "phase": row["phase"],
        "description": row["description"],
        "status": row["status"],
        "blocked_reason": row["blocked_reason"],
        "verification": row["verification"],
        "started_at": row["started_at"],
        "updated_at": row["updated_at"],
        "finished_at": row["finished_at"],
        "payload": payload,
    }


def _row_test(row) -> Dict[str, Any]:
    try:
        failures = json.loads(row["failures"] or "[]")
    except json.JSONDecodeError:
        failures = []
    return {
        "run_id": row["run_id"],
        "suite": row["suite"],
        "status": row["status"],
        "passed": int(row["passed"]),
        "failed": int(row["failed"]),
        "skipped": int(row["skipped"]),
        "duration_s": row["duration_s"],
        "command": row["command"],
        "report_path": row["report_path"],
        "failures": failures,
        "finished_at": row["finished_at"],
    }


def _row_git(row) -> Dict[str, Any]:
    try:
        files = json.loads(row["dirty_files"] or "[]")
    except json.JSONDecodeError:
        files = []
    return {
        "captured_at": row["captured_at"],
        "is_repo": bool(row["is_repo"]),
        "branch": row["branch"],
        "commit_short": row["commit_short"],
        "commit_subject": row["commit_subject"],
        "commit_time": row["commit_time"],
        "dirty_count": int(row["dirty_count"]),
        "dirty_files": files,
        "detail": row["detail"],
    }


def _row_issue(row) -> Dict[str, Any]:
    return {
        "fingerprint": row["fingerprint"],
        "title": row["title"],
        "category": row["category"],
        "detail": row["detail"],
        "status": row["status"],
        "first_seen": row["first_seen"],
        "last_seen": row["last_seen"],
        "resolved_at": row["resolved_at"],
    }
