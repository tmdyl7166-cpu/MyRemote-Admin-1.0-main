"""功能验收矩阵解析与真实完成度计算。

完成度只来自 `FEATURE_ACCEPTANCE_MATRIX.md` 的结构化状态，不使用文件数量或页面数量。
计分规则见 `feature_score()`，矩阵文件头部写明同一规则，避免两处口径漂移。
"""

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import config

IMPL_STATES = {"IMPLEMENTED", "TESTED", "VERIFIED"}

FORMULA_TEXT = (
    "验收=VERIFIED→1.0；验收=BLOCKED→0.0；"
    "测试∈{TESTED,VERIFIED}且后端∈{IMPLEMENTED,TESTED,VERIFIED}→0.8；"
    "后端=TESTED→0.8；后端=IMPLEMENTED→0.6；后端/前端=IN_PROGRESS→0.35；"
    "仅前端已实现而后端未实现→0.15（只算页面，不算功能）；其余 0。"
    "子系统百分比=该子系统功能得分的算术平均；总体百分比=全部功能得分的算术平均。"
    "数据库列只做展示，不作为计分门槛（部分功能不需要持久化）。"
)


class MatrixError(Exception):
    pass


class MatrixRow:
    __slots__ = ("fid", "subsystem", "name", "frontend", "backend", "database", "test", "acceptance", "note")

    def __init__(self, fid, subsystem, name, frontend, backend, database, test, acceptance, note=""):
        self.fid = fid
        self.subsystem = subsystem
        self.name = name
        self.frontend = frontend
        self.backend = backend
        self.database = database
        self.test = test
        self.acceptance = acceptance
        self.note = note

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.fid,
            "subsystem": self.subsystem,
            "name": self.name,
            "frontend": self.frontend,
            "backend": self.backend,
            "database": self.database,
            "test": self.test,
            "acceptance": self.acceptance,
            "note": self.note,
            "score": feature_score(self),
        }


def normalize_status(raw: str) -> Optional[str]:
    stripped = raw.strip().replace("`", "").replace("*", "")
    if not stripped:
        return None
    token = re.split(r"[\s（(，,/|]+", stripped)[0].upper()
    return token or None


def normalize_subsystem(raw: str) -> Optional[str]:
    key = raw.replace("`", "").replace("*", "").strip()
    return config.SUBSYSTEM_ALIASES.get(key.lower()) or config.SUBSYSTEM_ALIASES.get(key)


def feature_score(row: MatrixRow) -> float:
    acc, test, backend, frontend = row.acceptance, row.test, row.backend, row.frontend
    if acc == "VERIFIED":
        return 1.0
    if acc == "BLOCKED":
        return 0.0
    if test in IMPL_STATES and backend in IMPL_STATES:
        return 0.8
    if backend == "TESTED":
        return 0.8
    if backend == "IMPLEMENTED":
        return 0.6
    if backend == "IN_PROGRESS" or frontend == "IN_PROGRESS":
        return 0.35
    if frontend in IMPL_STATES and backend == "NOT_IMPLEMENTED":
        return 0.15
    return 0.0


def _parse(path: Path) -> Tuple[List[MatrixRow], List[str]]:
    if not path.exists():
        raise MatrixError(f"验收矩阵不存在: {path}")
    rows: List[MatrixRow] = []
    warnings: List[str] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        text = line.strip()
        if not text.startswith("|"):
            continue
        cells = [c.strip() for c in text.strip("|").split("|")]
        if len(cells) < 8:
            continue
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
            continue
        if cells[0].upper() in {"ID", "编号"}:
            continue
        subsystem = normalize_subsystem(cells[1])
        if not subsystem:
            warnings.append(f"第 {lineno} 行子系统无法识别：{cells[1]}")
            continue
        statuses = [normalize_status(c) for c in cells[3:8]]
        invalid = [f"第 {lineno} 行第 {i + 4} 列状态非法：{cells[3 + i]}" for i, s in enumerate(statuses) if s not in config.STATUS_VALUES]
        if invalid:
            warnings.extend(invalid)
            continue
        rows.append(
            MatrixRow(
                fid=cells[0],
                subsystem=subsystem,
                name=cells[2],
                frontend=statuses[0],
                backend=statuses[1],
                database=statuses[2],
                test=statuses[3],
                acceptance=statuses[4],
                note=cells[8] if len(cells) > 8 else "",
            )
        )
    if not rows:
        raise MatrixError("验收矩阵中没有解析到任何有效功能行")
    return rows, warnings


def parse_matrix(path: Path) -> Dict[str, Any]:
    rows, warnings = _parse(path)
    subsystems = []
    for key, label in config.SUBSYSTEM_ORDER:
        subset = [r for r in rows if r.subsystem == key]
        scores = [feature_score(r) for r in subset]
        total = len(subset)
        counts: Dict[str, int] = {}
        for r in subset:
            counts[r.acceptance] = counts.get(r.acceptance, 0) + 1
        done = sum(1 for s in scores if s >= 0.8)
        partial = sum(1 for s in scores if 0 < s < 0.8)
        subsystems.append(
            {
                "key": key,
                "name": label,
                "total": total,
                "done": done,
                "partial": partial,
                "not_started": total - done - partial,
                "percent": round(sum(scores) / total * 100, 1) if total else 0.0,
                "status_counts": counts,
            }
        )
    all_scores = [feature_score(r) for r in rows]
    return {
        "overall": round(sum(all_scores) / len(all_scores) * 100, 1),
        "source": str(path),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "warnings": warnings,
        "formula": FORMULA_TEXT,
        "totals": {
            "features": len(rows),
            "done": sum(1 for s in all_scores if s >= 0.8),
            "partial": sum(1 for s in all_scores if 0 < s < 0.8),
            "not_started": sum(1 for s in all_scores if s == 0),
        },
        "subsystems": subsystems,
    }


def matrix_rows(path: Path) -> List[Dict[str, Any]]:
    rows, _ = _parse(path)
    labels = dict(config.SUBSYSTEM_ORDER)
    result = []
    for row in rows:
        item = row.to_dict()
        item["subsystem_name"] = labels.get(row.subsystem, row.subsystem)
        result.append(item)
    return result
