"""测试输出解析：只用真实输出格式，解析不到时明确告警。"""

import sys
from pathlib import Path

from agent import test_collector as tc

PYTEST_OUT = """
============================= test session starts =============================
collected 143 items

backend/tests/test_policy_engine.py ..................................... [ 26%]
backend/tests/test_task_workflow_api.py ...F............................. [ 80%]

=================================== FAILURES ===================================
FAILED backend/tests/test_task_workflow_api.py::test_approve_task - AssertionError: assert 400 == 200

=================== 1 failed, 140 passed, 2 skipped, 12 warnings in 113.60s ===================
"""

VITEST_OUT = """
 ✓ src/test/App.test.tsx (4 tests) 32ms
 ❯ src/test/api.test.ts (3 tests | 1 failed) 12ms

 Test Files  3 passed | 1 failed (4)
      Tests  1 failed | 14 passed (15)
   Duration  2.34s
"""

PLAYWRIGHT_OUT = """
Running 6 tests using 1 worker

  ✓  1 [chromium] › e2e/login.spec.ts:5:1 › 登录成功 (1.2s)
  ✘  2 [chromium] › e2e/tasks.spec.ts:9:1 › 创建任务 (2.1s)

  1) [chromium] › e2e/tasks.spec.ts:9:1 › 创建任务 ────────────────
     TimeoutError: locator.click: Timeout 5000ms exceeded.

  5 passed (12.3s)
  1 failed
"""


def test_parse_pytest():
    result = tc.parse_pytest_output(PYTEST_OUT)
    assert result["passed"] == 140
    assert result["failed"] == 1
    assert result["skipped"] == 2
    assert result["duration_s"] == 113.6
    assert result["status"] == "failed"
    assert result["failures"][0]["name"] == "backend/tests/test_task_workflow_api.py::test_approve_task"
    assert "AssertionError" in result["failures"][0]["detail"]


def test_parse_vitest_with_ansi_colors():
    """真实 vitest 输出带 ANSI 颜色码，必须剥离后再解析。"""
    colored = (
        "\x1b[2m Test Files \x1b[22m \x1b[1m\x1b[32m4 passed\x1b[39m\x1b[22m (4)\n"
        "\x1b[2m      Tests \x1b[22m \x1b[1m\x1b[32m15 passed\x1b[39m\x1b[22m (15)\n"
        "\x1b[2m   Duration \x1b[22m 93.47s (environment 54%, import 37%)\n"
    )
    result = tc.parse_output("vitest", colored)
    assert result["passed"] == 15
    assert result["failed"] == 0
    assert result["duration_s"] == 93.47
    assert result["parse_warning"] == ""


def test_parse_vitest():
    result = tc.parse_vitest_output(VITEST_OUT)
    assert result["passed"] == 14
    assert result["failed"] == 1
    assert result["status"] == "failed"
    assert any("api.test.ts" in f["name"] for f in result["failures"])


def test_frontend_suite_is_parsed_as_vitest_not_pytest():
    """回归：suite=frontend 曾落到 pytest 解析器，把 "Test Files 4 passed" 当成 4 个用例。"""
    out = (
        " Test Files  4 passed (4)\n"
        "      Tests  15 passed (15)\n"
        "   Duration  98.69s (environment 57%, import 27%, setup 14%, tests 2%)\n"
    )
    result = tc.parse_output("frontend", out)
    assert result["passed"] == 15
    assert result["failed"] == 0
    assert result["parse_warning"] == ""


def test_parse_playwright():
    result = tc.parse_playwright_output(PLAYWRIGHT_OUT)
    assert result["passed"] == 5
    assert result["failed"] == 1
    assert any("tasks.spec.ts" in f["name"] for f in result["failures"])


def test_unparsable_output_warns():
    result = tc.parse_pytest_output("something totally unexpected")
    assert result["parse_warning"]
    assert result["passed"] == 0


def test_parse_junit_xml(tmp_path):
    xml = tmp_path / "report.xml"
    xml.write_text(
        """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest">
    <testcase classname="tests.a" name="test_ok" time="0.1"/>
    <testcase classname="tests.a" name="test_bad" time="0.2"><failure>boom</failure></testcase>
    <testcase classname="tests.a" name="test_skip" time="0.0"><skipped/></testcase>
  </testsuite>
</testsuites>""",
        encoding="utf-8",
    )
    result = tc.parse_junit_xml(xml)
    assert (result["passed"], result["failed"], result["skipped"]) == (1, 1, 1)
    assert result["failures"][0]["name"] == "tests.a::test_bad"


class _FakeClient:
    def __init__(self):
        self.events = []
        self.runs = []

    def event(self, **kwargs):
        self.events.append(kwargs)
        return {"ok": True}

    def test_run(self, **kwargs):
        self.runs.append(kwargs)
        return {"ok": True}


def test_run_suite_executes_real_command(tmp_path):
    script = tmp_path / "fake_suite.py"
    script.write_text("print('3 passed in 0.20s')\n", encoding="utf-8")
    client = _FakeClient()
    result = tc.run_suite(
        "pytest",
        f'"{sys.executable}" "{script}"',
        tmp_path,
        client,
        report_dir=tmp_path / "reports",
    )
    assert result["exit_code"] == 0
    assert result["passed"] == 3
    assert result["failed"] == 0
    assert result["status"] == "passed"
    assert Path(result["report_path"]).exists()
    assert client.events[0]["type"] == "test_started"
    assert client.runs[0]["passed"] == 3


def test_run_suite_marks_nonzero_exit_as_failure(tmp_path):
    script = tmp_path / "boom.py"
    script.write_text("import sys\nprint('no summary here')\nsys.exit(3)\n", encoding="utf-8")
    client = _FakeClient()
    result = tc.run_suite("pytest", f'"{sys.executable}" "{script}"', tmp_path, client, report_dir=tmp_path / "r")
    assert result["status"] == "failed"
    assert result["failed"] >= 1
    assert result["failures"][-1]["name"].startswith("pytest:exit-code-3")
