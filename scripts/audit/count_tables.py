"""只读：输出真实库的表清单与数量（用于审计报告口径核对）。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DB = REPO / "test_database.db"

conn = sqlite3.connect(DB)
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("db:", DB)
print("table_count:", len(tables))
print("tables:", ",".join(tables))
