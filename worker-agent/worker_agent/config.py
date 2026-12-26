"""Worker 配置：从 worker.yaml + 环境变量读取，缺关键项直接报错不猜。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class WorkerConfig:
    # 控制中心
    base_url: str = "http://127.0.0.1:8000"
    worker_ref: str = ""
    token: str = ""
    verify_tls: bool = True
    request_timeout: float = 30.0

    # 调度参与
    name: str = "external-worker"
    max_concurrency: int = 1
    poll_interval: float = 2.0
    heartbeat_interval: float = 15.0
    capabilities_interval: float = 300.0
    report_capabilities: bool = True

    # 执行
    executor: str = "http_probe"
    executor_timeout: float = 30.0
    extra_tools: List[str] = field(default_factory=list)
    environments: List[str] = field(default_factory=list)
    capability_tags: List[str] = field(default_factory=list)
    log_level: str = "INFO"


class ConfigError(RuntimeError):
    pass


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _load_yaml(path: Path) -> Dict[str, Any]:
    """只支持本包用到的极简 YAML（key: value 与小列表），解析失败直接报错。"""
    data: Dict[str, Any] = {}
    current_list: Optional[str] = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and current_list:
            data.setdefault(current_list, []).append(line.lstrip()[2:].strip())
            continue
        if ":" not in line:
            raise ConfigError(f"无法解析配置行：{raw}")
        key, value = line.split(":", 1)
        key, value = key.strip(), value.strip()
        if not value:
            current_list = key
            data.setdefault(key, [])
            continue
        current_list = None
        data[key] = value
    return data


def load_config(path: Optional[str] = None) -> WorkerConfig:
    cfg = WorkerConfig()
    if path:
        file_path = Path(path)
        if not file_path.exists():
            raise ConfigError(f"配置文件不存在：{file_path}")
        raw = _load_yaml(file_path)
        for key, value in raw.items():
            if not hasattr(cfg, key):
                raise ConfigError(f"未知配置项：{key}")
            current = getattr(cfg, key)
            if isinstance(current, bool):
                setattr(cfg, key, _as_bool(value, current))
            elif isinstance(current, int):
                setattr(cfg, key, int(value))
            elif isinstance(current, float):
                setattr(cfg, key, float(value))
            elif isinstance(current, list):
                setattr(cfg, key, list(value) if isinstance(value, list) else [str(value)])
            else:
                setattr(cfg, key, value)

    # 环境变量覆盖（部署时更常用；密钥不写进文件）
    cfg.base_url = os.environ.get("MR_BASE_URL", cfg.base_url)
    cfg.worker_ref = os.environ.get("MR_WORKER_REF", cfg.worker_ref)
    cfg.token = os.environ.get("MR_WORKER_TOKEN", cfg.token)
    cfg.name = os.environ.get("MR_WORKER_NAME", cfg.name)
    cfg.executor = os.environ.get("MR_WORKER_EXECUTOR", cfg.executor)
    if os.environ.get("MR_MAX_CONCURRENCY"):
        cfg.max_concurrency = int(os.environ["MR_MAX_CONCURRENCY"])
    if os.environ.get("MR_POLL_INTERVAL"):
        cfg.poll_interval = float(os.environ["MR_POLL_INTERVAL"])
    cfg.report_capabilities = _as_bool(os.environ.get("MR_REPORT_CAPABILITIES"), cfg.report_capabilities)
    cfg.verify_tls = _as_bool(os.environ.get("MR_VERIFY_TLS"), cfg.verify_tls)
    cfg.log_level = os.environ.get("MR_LOG_LEVEL", cfg.log_level)

    if not cfg.worker_ref or not cfg.token:
        raise ConfigError("缺少 worker_ref / token：请在控制中心创建 Worker 后把凭据写入配置或环境变量")
    if not cfg.worker_ref.startswith("WRK-"):
        raise ConfigError(f"worker_ref 形状不对：{cfg.worker_ref}")
    if cfg.max_concurrency < 1:
        raise ConfigError("max_concurrency 必须 >= 1")
    return cfg
