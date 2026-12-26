"""本地模型中心领域常量与统一状态定义（TASK-LOCAL-AI-P3-001）。"""
from __future__ import annotations

# 模型制品/版本/实例状态的正交分层：
# - 制品/版本表达“文件与登记可用性”；
# - 实例表达“运行进程生命周期”；
# - “文件存在/完整/格式支持/可加载”和“进程真实存活”必须实时核实，不能只看 DB 状态。
UNIFIED_MODEL_STATES = (
    "DISCOVERED",   # 目录扫描发现，尚未登记
    "REGISTERED",   # 已登记，等待/完成文件校验
    "VALIDATING",   # 正在校验文件/哈希
    "AVAILABLE",    # 文件存在、GGUF 头结构有效、哈希一致（仅代表可登记/可加载候选）
    "LOADING",      # 模型实例正在启动/加载
    "LOADED",       # 外部可观察条件：某版本已有 READY 实例（由实例派生，不直接落库）
    "RUNNING",      # 外部可观察条件：READY 实例进程存活且健康（由实时核实派生，不直接落库）
    "STOPPING",     # 正在停止实例
    "STOPPED",      # 实例已停止/进程已退出
    "ERROR",        # 校验/运行失败
    "UNAVAILABLE",  # 文件缺失、损坏或运行环境不满足
)

ARTIFACT_STATUSES = ("DISCOVERED", "REGISTERED", "AVAILABLE", "UNAVAILABLE", "ERROR", "RETIRED")
VERSION_STATUSES = ("DISCOVERED", "REGISTERED", "VALIDATING", "AVAILABLE", "UNAVAILABLE", "ERROR", "DEPRECATED")
INSTANCE_STATUSES = ("STOPPED", "LOADING", "READY", "UNHEALTHY", "FAILED", "STOPPING")
ACTIVE_INSTANCE_STATUSES = ("LOADING", "READY", "UNHEALTHY", "STOPPING")
TERMINAL_INSTANCE_STATUSES = ("STOPPED", "FAILED")

FILE_STATUSES = ("VALID", "MISSING", "CORRUPT", "HASH_MISMATCH", "UNSUPPORTED", "TOO_LARGE")
TEST_RUN_STATUSES = ("RUNNING", "SUCCEEDED", "FAILED")
TEST_TYPES = ("chat_completion",)
CAPABILITY_KEYS = ("chat", "completion", "embedding", "rerank", "tool_call", "vision", "reasoning", "code")

# 启动参数白名单与边界；API 不接受任意 CLI 参数或用户提供的可执行文件路径。
RUNTIME_DEFAULTS = {
    "context_length": 2048,
    "threads": 2,
    "gpu_layers": 0,
    "parallel": 1,
}
RUNTIME_PARAM_BOUNDS = {
    "context_length": (128, 131072),
    "threads": (1, 64),
    "gpu_layers": (0, 200),
    "parallel": (1, 4),
}
INFERENCE_BOUNDS = {
    "prompt_min_chars": 1,
    "prompt_max_chars": 8000,
    "max_tokens_min": 1,
    "max_tokens_max": 2048,
    "temperature_min": 0.0,
    "temperature_max": 2.0,
}

RUNTIME_LLAMA_CPP = "llama.cpp"
HOST_DEFAULT = "127.0.0.1"


def derive_unified_state(
    *,
    artifact_status: str,
    version_status: str | None = None,
    instance_status: str | None = None,
    live_healthy: bool | None = None,
    live_alive: bool | None = None,
) -> str:
    """把数据库分层状态 + 实时核实结果映射为统一展示状态；不篡改领域状态。"""
    if instance_status in ("LOADING", "STOPPING"):
        return instance_status
    if instance_status == "READY" and live_healthy is True and live_alive is not False:
        return "RUNNING"
    if instance_status == "READY" and live_alive is True and live_healthy is not True:
        return "UNHEALTHY"
    if instance_status in ("FAILED", "UNHEALTHY"):
        return "ERROR"
    if instance_status == "STOPPED":
        # 有 READY 历史但已停止，仍以制品/版本可用性为准
        pass
    if version_status in ("ERROR", "UNAVAILABLE") or artifact_status in ("ERROR", "UNAVAILABLE"):
        return "UNAVAILABLE" if version_status == "UNAVAILABLE" or artifact_status == "UNAVAILABLE" else "ERROR"
    if version_status in ("DISCOVERED", "REGISTERED", "VALIDATING", "AVAILABLE"):
        return version_status
    if artifact_status in UNIFIED_MODEL_STATES:
        return artifact_status
    return "REGISTERED"