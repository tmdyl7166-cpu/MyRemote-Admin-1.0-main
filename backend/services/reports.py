"""测试报告生成（A10 报告链路）

原则：
- 报告只能由**真实执行记录**生成：任务必须是 EXECUTED，且存在 task_executions 记录；
- 报告内容全部取自数据库（任务、执行、步骤、证据、执行输出），不写死任何演示结论；
- 生成后不可修改：重新生成会产出新 `report_id`，历史报告保留；
- `content_hash` = 规范化 JSON 的 SHA-256，可用于验证报告未被改动；
- 报告只引用证据的 `evidence_id` 与 `file_hash`，不复制证据原文，避免二次扩散。

导出格式：Markdown 与自包含 HTML（可直接用浏览器「打印 → 另存为 PDF」）。
本环境未安装 PDF 生成库，因此不谎称能直接输出 PDF。
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import (
    AttackScenarios,
    EnvironmentTargets,
    EvidenceRecords,
    Reports,
    TaskExecutions,
    TaskSteps,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
)
from backend.services.events import normalize_task_status

REPORT_TYPE = "task_execution"
FORMAT_VERSION = 1
EXECUTED_STATES = {"EXECUTED"}


class ReportError(Exception):
    """报告生成的可预期失败（404/409），由 API 层转换为 HTTP 错误。"""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_report_id() -> str:
    return f"RPT-{uuid.uuid4().hex[:10].upper()}"


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_digest(content: Dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(content).encode("utf-8")).hexdigest()


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _normalize_findings(output: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从执行输出里提取发现项（当前 Web/Authz/Data 三个 runner 的字段名不同，统一成同一结构）。"""
    if not isinstance(output, dict):
        return []
    raw = output.get("findings") or output.get("checks") or []
    if isinstance(raw, dict):
        raw = list(raw.values())
    items: List[Dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        items.append(
            {
                "name": str(entry.get("name") or entry.get("id") or "未命名检查项"),
                "passed": bool(entry.get("passed")),
                "detail": str(entry.get("detail") or ""),
            }
        )
    return items


def _latest_execution(db: Session, task: TestTasks) -> Optional[TaskExecutions]:
    return db.scalar(
        select(TaskExecutions)
        .where(TaskExecutions.task_id == task.id)
        .order_by(TaskExecutions.created_at.desc(), TaskExecutions.execution_id.desc())
        .limit(1)
    )


def _target_of(db: Session, task: TestTasks) -> Optional[EnvironmentTargets]:
    if not task.target:
        return None
    return db.scalar(select(EnvironmentTargets).where(EnvironmentTargets.target_id == task.target))


def build_report_content(
    db: Session,
    task: TestTasks,
    execution: TaskExecutions,
    *,
    generated_by: Optional[str],
) -> Dict[str, Any]:
    project = db.get(TestCampaigns, task.campaign_id) if task.campaign_id else None
    env = db.get(TestEnvironments, task.environment_id) if task.environment_id else None
    target = _target_of(db, task)
    scenario = db.get(AttackScenarios, task.scenario_id) if task.scenario_id else None
    tool = db.get(TestTools, task.tool_id) if task.tool_id else None

    steps = db.scalars(
        select(TaskSteps)
        .where(TaskSteps.task_id == task.id, TaskSteps.execution_id == execution.execution_id)
        .order_by(TaskSteps.step_no.asc())
    ).all()
    if not steps:
        steps = db.scalars(
            select(TaskSteps).where(TaskSteps.task_id == task.id).order_by(TaskSteps.step_no.asc())
        ).all()

    evidence = db.scalars(
        select(EvidenceRecords)
        .where(
            EvidenceRecords.task_id == task.id,
            EvidenceRecords.execution_id == execution.execution_id,
        )
        .order_by(EvidenceRecords.data_type.asc())
    ).all()

    findings = _normalize_findings(execution.output)
    failed_findings = [f for f in findings if not f["passed"]]

    evidence_hashes_ok = all(
        isinstance(e.file_hash, str) and len(e.file_hash) == 64 for e in evidence
    )
    steps_finished = all(
        (s.status or "").upper() not in {"", "RUNNING", "PLANNED"} for s in steps
    )
    integrity = {
        "task_status": normalize_task_status(task.status),
        "task_executed": normalize_task_status(task.status) in EXECUTED_STATES,
        "execution_status": execution.status,
        "execution_recorded": execution.status == "executed",
        "execution_linked_to_task": execution.task_id == task.id,
        "step_count": len(steps),
        "steps_all_finished": bool(steps) and steps_finished,
        "evidence_count": len(evidence),
        "evidence_hashes_present": bool(evidence) and evidence_hashes_ok,
        "evidence_linked_to_execution": all(e.execution_id == execution.execution_id for e in evidence),
    }
    integrity["passed"] = all(
        [
            integrity["task_executed"],
            integrity["execution_recorded"],
            integrity["execution_linked_to_task"],
            integrity["steps_all_finished"],
            integrity["evidence_hashes_present"],
            integrity["evidence_linked_to_execution"],
        ]
    )

    content: Dict[str, Any] = {
        "report_type": REPORT_TYPE,
        "format_version": FORMAT_VERSION,
        "generated_at": _iso(_utcnow()),
        "generated_by": generated_by,
        "project": {
            "project_id": project.campaign_id if project else None,
            "name": project.name if project else None,
            "status": project.status if project else None,
            "authorization": (project.scope or {}).get("authorization") if project else None,
        },
        "environment": {
            "environment_id": env.environment_id if env else None,
            "name": env.name if env else None,
            "env_type": env.env_type if env else None,
            "isolation_level": env.isolation_level if env else None,
            "isolation_verified": bool(env.isolation_verified) if env else None,
            "network_cidr": env.network_cidr if env else None,
            "status": env.status if env else None,
        },
        "target": {
            "target_id": target.target_id if target else task.target,
            "name": target.name if target else None,
            "target_type": target.target_type if target else None,
            "address": target.address if target else None,
            "port": target.port if target else None,
            "verified_ips": list(target.verified_ips or []) if target else [],
        },
        "task": {
            "task_id": task.task_id,
            "name": task.name,
            "status": normalize_task_status(task.status),
            "priority": task.priority,
            "created_at": _iso(task.created_at),
            "approved_at": _iso(task.approved_at),
            "completed_at": _iso(task.completed_at),
        },
        "scenario": {"scenario_id": scenario.scenario_id if scenario else None, "name": scenario.name if scenario else None},
        "tool": {
            "tool_id": tool.tool_id if tool else None,
            "name": tool.name if tool else None,
            "plugin_key": tool.plugin_key if tool else None,
        },
        "execution": {
            "execution_id": execution.execution_id,
            "runner_key": execution.runner_key,
            "status": execution.status,
            "attempt_number": execution.attempt_number,
            "started_at": _iso(execution.started_at),
            "finished_at": _iso(execution.finished_at),
            "summary": execution.output_summary,
            "error": execution.error,
        },
        "steps": [
            {
                "step_id": s.step_id,
                "step_no": s.step_no,
                "name": s.name,
                "status": s.status,
                "duration_ms": s.duration_ms,
                "started_at": _iso(s.started_at),
                "finished_at": _iso(s.finished_at),
                "log_ref": s.log_ref,
                "error": s.error,
            }
            for s in steps
        ],
        "findings": {
            "total": len(findings),
            "failed": len(failed_findings),
            "passed": len(findings) - len(failed_findings),
            "items": findings,
        },
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "data_type": e.data_type,
                "file_hash": e.file_hash,
                "file_size": e.file_size,
                "hash_verification_status": e.hash_verification_status,
                "captured_at": _iso(e.captured_at),
                "captured_by": e.captured_by,
                "execution_id": e.execution_id,
            }
            for e in evidence
        ],
        "integrity": integrity,
        "data_sources": [
            "test_campaigns",
            "test_environments",
            "environment_targets",
            "test_tasks",
            "task_executions",
            "task_steps",
            "evidence_records",
        ],
        "limitations": [
            "本报告只汇总平台内真实记录；不包含未接入的防御侧告警/拦截数据。",
            "报告不复制证据原文，仅引用证据编号与哈希；原文需在证据中心按权限查看。",
            "发现项来自执行器输出，未通过项不等于已被利用，也不等于业务系统一定存在漏洞。",
        ],
    }
    return content


def generate_report(db: Session, task: TestTasks, *, generated_by: Optional[str]) -> Reports:
    """由任务最近一次真实执行生成报告；任务未执行完成时拒绝生成。"""
    status_value = normalize_task_status(task.status)
    if status_value not in EXECUTED_STATES:
        raise ReportError(f"任务状态为 {status_value}，只有 EXECUTED 的任务可以生成报告", status_code=409)
    execution = _latest_execution(db, task)
    if execution is None:
        raise ReportError("任务没有执行记录，不能生成报告", status_code=409)
    if execution.status != "executed":
        raise ReportError(f"最近一次执行状态为 {execution.status}，不能生成报告", status_code=409)

    content = build_report_content(db, task, execution, generated_by=generated_by)
    digest = content_digest(content)
    report = Reports(
        report_id=new_report_id(),
        report_type=REPORT_TYPE,
        format_version=FORMAT_VERSION,
        project_id=task.campaign_id,
        environment_id=task.environment_id,
        task_id=task.id,
        execution_id=execution.execution_id,
        title=f"{task.task_id} 测试报告 · {content['project']['name'] or '未命名项目'}",
        status="generated",
        content=content,
        content_hash=digest,
        evidence_count=len(content["evidence"]),
        step_count=len(content["steps"]),
        generated_by=generated_by,
        generated_at=_utcnow(),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def report_to_dict(report: Reports, *, include_content: bool = False) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": report.id,
        "report_id": report.report_id,
        "report_type": report.report_type,
        "format_version": report.format_version,
        "project_id": report.project_id,
        "environment_id": report.environment_id,
        "task_id": report.task_id,
        "execution_id": report.execution_id,
        "title": report.title,
        "status": report.status,
        "content_hash": report.content_hash,
        "evidence_count": report.evidence_count,
        "step_count": report.step_count,
        "generated_by": report.generated_by,
        "generated_at": report.generated_at,
        "notes": report.notes,
    }
    if include_content:
        data["content"] = report.content or {}
    return data


# --- 导出渲染 ---

def render_markdown(report: Reports) -> str:
    c: Dict[str, Any] = report.content or {}
    project = c.get("project", {})
    env = c.get("environment", {})
    target = c.get("target", {})
    task = c.get("task", {})
    execution = c.get("execution", {})
    findings = c.get("findings", {})
    integrity = c.get("integrity", {})

    def cell(value: Any) -> str:
        if value is None or value == "":
            return "—"
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines: List[str] = [
        f"# {report.title}",
        "",
        f"- 报告编号：`{report.report_id}`（格式版本 v{report.format_version}）",
        f"- 生成时间：{report.generated_at.isoformat() if report.generated_at else '—'}",
        f"- 生成人：{report.generated_by or '—'}",
        f"- 内容哈希（SHA-256）：`{report.content_hash}`",
        "",
        "## 1. 基本信息",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 项目 | {cell(project.get('project_id'))} · {cell(project.get('name'))} |",
        f"| 环境 | {cell(env.get('environment_id'))} · {cell(env.get('name'))}（{cell(env.get('env_type'))} / {cell(env.get('isolation_level'))}） |",
        f"| 隔离验证 | {'已通过' if env.get('isolation_verified') else '未通过'} |",
        f"| 目标 | {cell(target.get('target_id'))} · {cell(target.get('address'))}:{cell(target.get('port'))}（{cell(target.get('target_type'))}） |",
        f"| 任务 | {cell(task.get('task_id'))} · {cell(task.get('name'))}（{cell(task.get('status'))}） |",
        f"| 执行 | {cell(execution.get('execution_id'))} · {cell(execution.get('runner_key'))}（{cell(execution.get('status'))}） |",
        f"| 执行摘要 | {cell(execution.get('summary'))} |",
        "",
        "## 2. 执行步骤",
        "",
        "| # | 步骤 | 状态 | 耗时(ms) | 证据/日志引用 |",
        "|---|---|---|---|---|",
    ]
    for s in c.get("steps", []):
        lines.append(
            f"| {cell(s.get('step_no'))} | {cell(s.get('name'))} | {cell(s.get('status'))} | {cell(s.get('duration_ms'))} | {cell(s.get('log_ref'))} |"
        )
    if not c.get("steps"):
        lines.append("| — | 无步骤记录 | — | — | — |")

    lines += [
        "",
        "## 3. 发现项",
        "",
        f"共 {findings.get('total', 0)} 项，未通过 {findings.get('failed', 0)} 项，通过 {findings.get('passed', 0)} 项。",
        "",
        "| 检查项 | 结果 | 说明 |",
        "|---|---|---|",
    ]
    for f in findings.get("items", []):
        lines.append(f"| {cell(f.get('name'))} | {'通过' if f.get('passed') else '未通过'} | {cell(f.get('detail'))} |")
    if not findings.get("items"):
        lines.append("| — | — | 执行器未返回结构化发现项 |")

    lines += [
        "",
        "## 4. 证据",
        "",
        "| 证据编号 | 类型 | SHA-256 | 大小(B) | 归属执行 |",
        "|---|---|---|---|---|",
    ]
    for e in c.get("evidence", []):
        lines.append(
            f"| `{cell(e.get('evidence_id'))}` | {cell(e.get('data_type'))} | `{cell(e.get('file_hash'))}` | {cell(e.get('file_size'))} | {cell(e.get('execution_id'))} |"
        )
    if not c.get("evidence"):
        lines.append("| — | 无证据记录 | — | — | — |")

    lines += [
        "",
        "## 5. 数据完整性校验",
        "",
        "| 校验项 | 结果 |",
        "|---|---|",
        f"| 任务为 EXECUTED | {'是' if integrity.get('task_executed') else '否'} |",
        f"| 执行记录 executed 且归属该任务 | {'是' if integrity.get('execution_recorded') and integrity.get('execution_linked_to_task') else '否'} |",
        f"| 步骤全部结束（{integrity.get('step_count', 0)} 步） | {'是' if integrity.get('steps_all_finished') else '否'} |",
        f"| 证据哈希齐备（{integrity.get('evidence_count', 0)} 条） | {'是' if integrity.get('evidence_hashes_present') else '否'} |",
        f"| 证据归属同一次执行 | {'是' if integrity.get('evidence_linked_to_execution') else '否'} |",
        "",
        f"**结论：{'数据完整性校验通过' if integrity.get('passed') else '数据完整性校验未通过，报告不能作为验收依据'}。**",
        "",
        "## 6. 说明与限制",
        "",
    ]
    lines += [f"- {item}" for item in c.get("limitations", [])]
    lines += [
        "",
        "---",
        "本报告由 MyRemote-Admin-1.0 依据平台内真实记录自动生成；所有编号可在对应中心按权限查询。",
    ]
    return "\n".join(lines)


def render_html(report: Reports) -> str:
    """自包含 HTML（内联样式 + 打印样式），浏览器可直接打印为 PDF。"""
    markdown = render_markdown(report)
    body_lines: List[str] = []
    in_table = False
    for raw in markdown.split("\n"):
        line = raw.rstrip()
        escaped = html_lib.escape(line)
        if line.startswith("# "):
            body_lines.append(f"<h1>{html_lib.escape(line[2:])}</h1>")
            in_table = False
        elif line.startswith("## "):
            body_lines.append(f"<h2>{html_lib.escape(line[3:])}</h2>")
            in_table = False
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= {"-", ":"} and c for c in cells):
                continue
            if not in_table:
                body_lines.append("<table>")
                in_table = True
                body_lines.append("<tr>" + "".join(f"<th>{html_lib.escape(c)}</th>" for c in cells) + "</tr>")
            else:
                body_lines.append("<tr>" + "".join(f"<td>{html_lib.escape(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            body_lines.append("</table>")
            in_table = False
        if line.startswith("- "):
            body_lines.append(f"<li>{html_lib.escape(line[2:])}</li>")
        elif line == "---":
            body_lines.append("<hr/>")
        elif escaped.strip():
            body_lines.append(f"<p>{escaped}</p>")
    if in_table:
        body_lines.append("</table>")

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>{html_lib.escape(report.title)}</title>
<style>
 body {{ font-family: "Microsoft YaHei", "Segoe UI", sans-serif; margin: 32px auto; max-width: 980px; color: #111827; line-height: 1.65; }}
 h1 {{ font-size: 24px; border-bottom: 2px solid #111827; padding-bottom: 8px; }}
 h2 {{ font-size: 18px; margin-top: 28px; }}
 table {{ border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 13px; }}
 th, td {{ border: 1px solid #d1d5db; padding: 6px 8px; text-align: left; vertical-align: top; word-break: break-all; }}
 th {{ background: #f3f4f6; }}
 code {{ background: #f3f4f6; padding: 1px 4px; border-radius: 3px; }}
 hr {{ border: none; border-top: 1px solid #e5e7eb; margin: 24px 0; }}
 @media print {{ body {{ margin: 0; max-width: none; }} h2 {{ page-break-after: avoid; }} table {{ page-break-inside: auto; }} tr {{ page-break-inside: avoid; }} }}
</style></head>
<body>
{chr(10).join(body_lines)}
</body></html>"""
