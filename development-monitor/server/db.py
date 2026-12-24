"""SQLite 事件库（独立数据库，不复用业务库）。

设计要点：
- 单文件 SQLite + WAL，写入串行化（RLock），事件表以自增 id 作为游标；
- event_id 唯一，重复上报只保留一条（幂等去重）；
- 所有时间戳使用本机本地时间（带时区偏移），便于人读。
"""

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    ts TEXT NOT NULL,
    received_at TEXT NOT NULL,
    category TEXT NOT NULL,
    type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info',
    source TEXT NOT NULL DEFAULT 'unknown',
    title TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT '',
    payload TEXT NOT NULL DEFAULT '{}',
    task_id TEXT,
    duplicate_of INTEGER
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_category ON events(category);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);

CREATE TABLE IF NOT EXISTS ai_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    phase TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    blocked_reason TEXT NOT NULL DEFAULT '',
    verification TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT,
    payload TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_ai_tasks_status ON ai_tasks(status);

CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL UNIQUE,
    suite TEXT NOT NULL,
    status TEXT NOT NULL,
    passed INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    duration_s REAL,
    command TEXT NOT NULL DEFAULT '',
    report_path TEXT NOT NULL DEFAULT '',
    failures TEXT NOT NULL DEFAULT '[]',
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_test_runs_suite ON test_runs(suite);

CREATE TABLE IF NOT EXISTS git_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at TEXT NOT NULL,
    is_repo INTEGER NOT NULL DEFAULT 0,
    branch TEXT NOT NULL DEFAULT '',
    commit_short TEXT NOT NULL DEFAULT '',
    commit_subject TEXT NOT NULL DEFAULT '',
    commit_time TEXT NOT NULL DEFAULT '',
    dirty_count INTEGER NOT NULL DEFAULT 0,
    dirty_files TEXT NOT NULL DEFAULT '[]',
    detail TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(status);
"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    # --- 基础 ---
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> List[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, tuple(params)).fetchall())

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> Optional[sqlite3.Row]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- 事件 ---
    def insert_event(self, event: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """返回 (事件字典, 是否为重复事件)。event_id 冲突即视为重复。"""
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM events WHERE event_id = ?", (event["event_id"],)
            ).fetchone()
            if existing is not None:
                return row_to_event(existing), True
            cur = self._conn.execute(
                """INSERT INTO events
                   (event_id, ts, received_at, category, type, severity, source,
                    title, message, payload, task_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    event["event_id"],
                    event["ts"],
                    event["received_at"],
                    event["category"],
                    event["type"],
                    event["severity"],
                    event["source"],
                    event["title"],
                    event["message"],
                    json.dumps(event["payload"], ensure_ascii=False),
                    event.get("task_id"),
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM events WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return row_to_event(row), False

    def list_events(
        self,
        limit: int = 100,
        after_id: int = 0,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        source: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM events WHERE id > ?"
        params: List[Any] = [after_id]
        if category:
            sql += " AND category = ?"
            params.append(category)
        if severity:
            sql += " AND severity = ?"
            params.append(severity)
        if source:
            sql += " AND source = ?"
            params.append(source)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, min(limit, 1000)))
        rows = self.query(sql, params)
        return [row_to_event(r) for r in rows]

    def last_event_id(self) -> int:
        row = self.query_one("SELECT COALESCE(MAX(id), 0) AS m FROM events")
        return int(row["m"]) if row else 0

    def event_counts(self) -> Dict[str, int]:
        rows = self.query("SELECT category, COUNT(*) AS n FROM events GROUP BY category")
        counts = {r["category"]: int(r["n"]) for r in rows}
        counts["total"] = int(self.query_one("SELECT COUNT(*) AS n FROM events")["n"])
        return counts


def row_to_event(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        payload = {"_raw": row["payload"]}
    return {
        "id": int(row["id"]),
        "event_id": row["event_id"],
        "ts": row["ts"],
        "received_at": row["received_at"],
        "category": row["category"],
        "type": row["type"],
        "severity": row["severity"],
        "source": row["source"],
        "title": row["title"],
        "message": row["message"],
        "payload": payload,
        "task_id": row["task_id"],
    }
