"""测试结果采集：解析 pytest / Vitest / Playwright 的真实输出。

只统计真实执行输出，不做任何估算；解析失败时返回 0 并通过 `parse_warning` 暴露原因。
"""

import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_SUITE_PARSERS = {}

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    """Vitest / Playwright 默认给数字加 ANSI 颜色，先剥离再解析，否则汇总行匹配不到。"""
    return _ANSI_RE.sub("", text)


def _int(text: str, word: str) -> int:
    m = re.search(rf"(\d+)\s+{word}\b", text)
    return int(m.group(1)) if m else 0


def _duration(text: str) -> Optional[float]:
    matches = re.findall(r"(?:in|Duration)\s+([\d.]+)\s*s", text)
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None


def parse_pytest_output(text: str) -> Dict[str, Any]:
    failures: List[Dict[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("FAILED ") or stripped.startswith("ERROR "):
            body = stripped.split(" ", 1)[1]
            name, _, detail = body.partition(" - ")
            failures.append({"name": name.strip(), "detail": (detail or stripped)[:400]})
    result = {
        "passed": _int(text, "passed"),
        "failed": _int(text, "failed") + _int(text, "error") + _int(text, "errors"),
        "skipped": _int(text, "skipped") + _int(text, "xfailed"),
        "duration_s": _duration(text),
        "failures": failures,
        "parse_warning": "" if re.search(r"\d+\s+(passed|failed|error)", text) else "未在输出中找到 pytest 汇总行",
    }
    result["status"] = "passed" if result["failed"] == 0 and result["passed"] > 0 else "failed"
    return result


def parse_vitest_output(text: str) -> Dict[str, Any]:
    failures: List[Dict[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("FAIL "):
            failures.append({"name": stripped[5:].strip()[:200], "detail": stripped[:400]})
        elif stripped.startswith("×") or stripped.startswith("✕"):
            failures.append({"name": stripped[1:].strip()[:200], "detail": stripped[:400]})
        elif stripped.startswith("❯"):
            node = stripped[1:].strip()
            m_node = re.match(r"(\S+\.(?:test|spec)\.[A-Za-z0-9]+)", node)
            failures.append({"name": (m_node.group(1) if m_node else node)[:200], "detail": stripped[:400]})
    tests_line = ""
    m = re.search(r"^\s*Tests\s+(.+)$", text, re.M)
    if m:
        tests_line = m.group(1)
    def count(word: str) -> int:
        mm = re.search(rf"(\d+)\s+{word}", tests_line)
        return int(mm.group(1)) if mm else _int(text, word)
    result = {
        "passed": count("passed"),
        "failed": count("failed"),
        "skipped": count("skipped") + count("todo"),
        "duration_s": _duration(text),
        "failures": failures,
        "parse_warning": "" if tests_line else "未在输出中找到 Vitest 汇总行",
    }
    result["status"] = "passed" if result["failed"] == 0 and result["passed"] > 0 else "failed"
    return result


def parse_playwright_output(text: str) -> Dict[str, Any]:
    failures: List[Dict[str, str]] = []
    for line in text.splitlines():
        m = re.match(r"^\s+\d+\)\s+(.+)$", line)
        if m:
            failures.append({"name": m.group(1).strip()[:200], "detail": line.strip()[:400]})
    result = {
        "passed": _int(text, "passed"),
        "failed": _int(text, "failed"),
        "skipped": _int(text, "skipped"),
        "duration_s": _duration(text),
        "failures": failures,
        "parse_warning": "" if re.search(r"\d+\s+(passed|failed)", text) else "未在输出中找到 Playwright 汇总行",
    }
    result["status"] = "passed" if result["failed"] == 0 and result["passed"] > 0 else "failed"
    return result


def parse_output(suite: str, text: str) -> Dict[str, Any]:
    text = strip_ansi(text)
    key = suite.lower()
    if key.startswith("pytest") or key.startswith("backend"):
        return parse_pytest_output(text)
    # frontend 跑的是 Vitest：如果不在这里识别，会落到 pytest 解析器，
    # 把 "Test Files 4 passed" 里的 4 当成通过用例数（真实为 15）。
    if (
        key.startswith("vitest")
        or key.startswith("unit")
        or key.startswith("frontend")
        or key.startswith("js")
    ):
        return parse_vitest_output(text)
    if key.startswith("playwright") or key.startswith("e2e"):
        return parse_playwright_output(text)
    for name, parser in (("pytest", parse_pytest_output), ("vitest", parse_vitest_output), ("playwright", parse_playwright_output)):
        result = parser(text)
        if not result["parse_warning"]:
            return result
    return parse_pytest_output(text)


def parse_junit_xml(path: Path) -> Dict[str, Any]:
    """解析 JUnit XML 报告（pytest --junitxml / Vitest junit reporter 通用）。"""
    tree = ET.parse(str(path))
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    passed = failed = skipped = 0
    failures: List[Dict[str, str]] = []
    duration = 0.0
    for suite in suites:
        for case in suite.findall("testcase"):
            duration += float(case.get("time") or 0)
            name = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
            bad = case.find("failure") is not None or case.find("error") is not None
            if bad:
                failed += 1
                node = case.find("failure") if case.find("failure") is not None else case.find("error")
                failures.append({"name": name, "detail": (node.text or "")[:400] if node is not None else ""})
            elif case.find("skipped") is not None:
                skipped += 1
            else:
                passed += 1
    return {
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "duration_s": round(duration, 2),
        "failures": failures,
        "parse_warning": "",
        "status": "passed" if failed == 0 and passed > 0 else "failed",
    }


def run_suite(
    suite: str,
    command: str,
    cwd: Path,
    client,
    report_dir: Optional[Path] = None,
    timeout: int = 1800,
) -> Dict[str, Any]:
    """执行一次真实测试命令，落盘原始输出，上报解析结果。"""
    cwd = Path(cwd)
    started = time.time()
    client.event(
        category="test",
        type="test_started",
        title=f"启动测试：{suite}",
        message=command,
        severity="info",
        source="test-collector",
        payload={"suite": suite, "command": command, "cwd": str(cwd)},
    )
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        output = (proc.stdout or "") + "\n" + (proc.stderr or "")
        exit_code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = f"命令超时（{timeout}s）\n{exc.stdout or ''}\n{exc.stderr or ''}"
        exit_code = -1
    duration = round(time.time() - started, 2)
    parsed = parse_output(suite, output)
    if parsed["duration_s"] is None:
        parsed["duration_s"] = duration
    if exit_code != 0 and parsed["failed"] == 0:
        parsed["failed"] = 1
        parsed["failures"].append({"name": f"{suite}:exit-code-{exit_code}", "detail": output.strip()[-400:]})
        parsed["status"] = "failed"
    elif exit_code == 0 and parsed["passed"] == 0 and parsed["failed"] == 0:
        # 解析不到汇总行但进程成功退出（例如 -qq 抹掉了汇总）：按通过处理，同时保留 parse_warning
        parsed["status"] = "passed"

    report_path = ""
    if report_dir is not None:
        report_dir = Path(report_dir)
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_file = report_dir / f"{suite}-{stamp}.log"
        log_file.write_text(output, encoding="utf-8", errors="replace")
        report_path = str(log_file)

    client.test_run(
        suite=suite,
        passed=parsed["passed"],
        failed=parsed["failed"],
        skipped=parsed["skipped"],
        duration_s=parsed["duration_s"],
        command=command,
        report_path=report_path,
        failures=parsed["failures"],
        status=parsed["status"],
    )
    return {
        "suite": suite,
        "exit_code": exit_code,
        "status": parsed["status"],
        "passed": parsed["passed"],
        "failed": parsed["failed"],
        "skipped": parsed["skipped"],
        "duration_s": parsed["duration_s"],
        "failures": parsed["failures"],
        "report_path": report_path,
        "parse_warning": parsed["parse_warning"],
    }
