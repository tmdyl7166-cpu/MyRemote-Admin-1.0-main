"""受控子进程探针适配器（TASK-EXECUTION-004 / 0035）

用途：提供一个**真实可被硬取消**的内置工具，让"取消 / 超时"能在真实执行路径上被验证，
而不是只改数据库状态。

做法：
- 命令只能来自 `services/process_control.py` 的可信白名单（`sleep_probe` / `tree_probe`）；
- 参数只有数值时长，范围由白名单校验；
- 进程由执行引擎注入的 `process_hook` 启动（进 Job Object / 独立进程组），
  因此取消/超时能终止整棵进程树；
- 没有钩子（例如在生命周期检测里被调用）时**直接拦截**，不回退到裸 `subprocess`。
"""

from __future__ import annotations

from typing import Any, Dict, List

from backend.services import process_control as pc
from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    PythonAdapter,
)

MAX_SECONDS = 600.0


class ProcProbeAdapter(PythonAdapter):
    tool_key = "proc_probe"
    name = "受控子进程探针"
    adapter_version = "1.0.0"
    requires_target = False
    capabilities = ["process_control", "cancel", "timeout"]
    limitations = [
        "只运行仓库内固定 helper（sleep_probe / tree_probe），不接受任意命令行",
        "用于验证执行控制的真实终止，不做任何网络或系统变更操作",
    ]

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons: List[str] = []
        if ctx.process_hook is None and not ctx.precheck:
            reasons.append("当前上下文没有受监督进程钩子，拒绝启动进程（不允许退回裸 subprocess）")
        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        # 本工具不接触目标与环境，只在本机跑固定 helper；授权由统一执行引擎的门禁负责
        return AdapterCheck(ok=True, reasons=[], details={"scope": "host_local"})

    # ---- 参数 ----

    @staticmethod
    def _params(ctx: AdapterContext) -> Dict[str, Any]:
        params = dict(ctx.params or {})
        command = str(params.get("command") or "sleep_probe")
        if command not in pc.TRUSTED_COMMANDS:
            raise ValueError(f"未知命令键：{command}（可用：{pc.trusted_command_keys()}）")
        spec = pc.TRUSTED_COMMANDS[command]
        cleaned: Dict[str, Any] = {"command": command}
        for name, kind, low, high in spec["params"]:
            raw = params.get(name, 3.0 if kind == "float" else 0)
            try:
                value = float(raw) if kind == "float" else int(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"参数 {name} 不是合法数值：{raw!r}") from exc
            if value < low or value > min(high, MAX_SECONDS):
                raise ValueError(f"参数 {name}={value} 超出允许范围 [{low}, {min(high, MAX_SECONDS)}]")
            cleaned[name] = value
        # 只需要传白名单里存在的参数键
        cleaned = {k: v for k, v in cleaned.items() if k == "command" or k in {p[0] for p in spec["params"]}}
        return cleaned

    # ---- 真实执行 ----

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:
        params = self._params(ctx)
        command = params.pop("command")
        timeout = ctx.deadline_seconds
        if timeout is None:
            timeout = float(ctx.timeout_seconds or 30)
        timeout = max(1.0, min(float(timeout), MAX_SECONDS + 5))
        proc = ctx.process_hook(command, params)  # type: ignore[misc]
        code = proc.wait(timeout=timeout + 10)
        stdout = proc.read_stdout(65536).decode("utf-8", errors="replace")
        stderr = proc.read_stderr(8192).decode("utf-8", errors="replace")
        snapshot = proc.snapshot()
        evidence = [
            {
                "data_type": "host_baseline",
                "source": f"proc_probe:{command}",
                "content": (
                    f"command={command} pid={snapshot.pid} child_pids={snapshot.child_pids}\n"
                    f"exit_code={snapshot.exit_code} kill_reason={snapshot.kill_reason} "
                    f"tree_killed={snapshot.tree_killed} elapsed_ms={snapshot.elapsed_ms}\n"
                    f"--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}"
                ).encode("utf-8"),
            }
        ]
        metrics: Dict[str, Any] = {
            "pid": snapshot.pid,
            "child_pids": snapshot.child_pids,
            "exit_code": snapshot.exit_code,
            "elapsed_ms": snapshot.elapsed_ms,
            "kill_reason": snapshot.kill_reason,
            "tree_killed": snapshot.tree_killed,
        }
        if snapshot.kill_reason == pc.KILL_CANCEL:
            return AdapterOutcome(
                status="cancelled",
                summary=f"受控子进程被取消（pid={snapshot.pid}，整树终止={snapshot.tree_killed}）",
                metrics=metrics,
                evidence=evidence,
                error="执行被取消（进程已被真实终止）",
                limitations=list(self.limitations),
                command=[command, str(params)],
            )
        if snapshot.kill_reason in (pc.KILL_TIMEOUT, pc.KILL_BUDGET):
            return AdapterOutcome(
                status="timeout",
                summary=f"受控子进程超时被终止（pid={snapshot.pid}，原因={snapshot.kill_reason}）",
                metrics=metrics,
                evidence=evidence,
                error=f"执行超时（{snapshot.kill_reason}），进程已被真实终止",
                limitations=list(self.limitations),
                command=[command, str(params)],
            )
        if code == 0:
            return AdapterOutcome(
                status="executed",
                summary=f"受控子进程正常结束（pid={snapshot.pid}，耗时 {snapshot.elapsed_ms} ms）",
                metrics=metrics,
                evidence=evidence,
                limitations=list(self.limitations),
                command=[command, str(params)],
            )
        return AdapterOutcome(
            status="failed",
            summary=f"受控子进程异常退出（pid={snapshot.pid}，exit={code}）",
            metrics=metrics,
            evidence=evidence,
            error=(stderr.strip()[:300] or f"退出码 {code}"),
            limitations=list(self.limitations),
            command=[command, str(params)],
        )
