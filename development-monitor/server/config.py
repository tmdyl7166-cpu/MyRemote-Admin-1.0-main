"""Live Development Monitor —— 运行配置。

监控服务为独立子项目：只读取本仓库状态，不写入业务后端与业务前端。
默认只监听本机回环地址，不开放公网。
"""

import os
from pathlib import Path

# development-monitor/server/config.py -> development-monitor -> 仓库根
DM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = DM_DIR.parent

DEFAULT_DB = DM_DIR / "database" / "monitor.db"

# 矩阵文件位置：文档已归档到 docs/ 下，这里按"新位置优先、旧根目录兜底"解析
MATRIX_CANDIDATES = (
    REPO_ROOT / "docs" / "status" / "FEATURE_ACCEPTANCE_MATRIX.md",
    REPO_ROOT / "docs" / "FEATURE_ACCEPTANCE_MATRIX.md",
    REPO_ROOT / "FEATURE_ACCEPTANCE_MATRIX.md",
)
DEFAULT_MATRIX = next((p for p in MATRIX_CANDIDATES if p.exists()), MATRIX_CANDIDATES[0])
FRONTEND_DIST = DM_DIR / "frontend" / "dist"

HOST = os.environ.get("MONITOR_HOST", "127.0.0.1")
PORT = int(os.environ.get("MONITOR_PORT", "8787"))
PROJECT_NAME = os.environ.get("MONITOR_PROJECT", "MyRemote-Admin-1.0")

# 只监听回环：显式禁止 0.0.0.0 / 公网绑定
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

# 九大核心子系统（顺序即前端展示顺序）
SUBSYSTEM_ORDER = [
    ("attack_simulation", "Attack Simulation"),
    ("defense_intelligence", "Defense Intelligence"),
    ("link_simulation", "Link Simulation"),
    ("test_application_factory", "Test Application Factory"),
    ("vulnerability_analysis", "Vulnerability Analysis"),
    ("tool_registry", "Tool Registry"),
    ("evidence_center", "Evidence Center"),
    ("optimization_center", "Optimization Center"),
    ("blockchain_wallet", "Blockchain & Wallet Security"),
]

# 矩阵中允许出现的子系统写法 -> 规范 key
SUBSYSTEM_ALIASES = {
    "attack simulation": "attack_simulation",
    "attack_simulation": "attack_simulation",
    "attacksimulation": "attack_simulation",
    "攻击模拟": "attack_simulation",
    "攻击模拟中心": "attack_simulation",
    "defense intelligence": "defense_intelligence",
    "defense_intelligence": "defense_intelligence",
    "防御情报": "defense_intelligence",
    "防御情报中心": "defense_intelligence",
    "link simulation": "link_simulation",
    "link_simulation": "link_simulation",
    "链接安全模拟": "link_simulation",
    "链接模拟": "link_simulation",
    "test application factory": "test_application_factory",
    "test_application_factory": "test_application_factory",
    "应用工厂": "test_application_factory",
    "测试应用工厂": "test_application_factory",
    "vulnerability analysis": "vulnerability_analysis",
    "vulnerability_analysis": "vulnerability_analysis",
    "漏洞分析": "vulnerability_analysis",
    "漏洞分析中心": "vulnerability_analysis",
    "tool registry": "tool_registry",
    "tool_registry": "tool_registry",
    "工具注册": "tool_registry",
    "安全测试工具": "tool_registry",
    "evidence center": "evidence_center",
    "evidence_center": "evidence_center",
    "证据中心": "evidence_center",
    "测试证据中心": "evidence_center",
    "optimization center": "optimization_center",
    "optimization_center": "optimization_center",
    "优化中心": "optimization_center",
    "测试优化中心": "optimization_center",
    "blockchain": "blockchain_wallet",
    "blockchain & wallet security": "blockchain_wallet",
    "blockchain_wallet": "blockchain_wallet",
    "blockchain & wallet": "blockchain_wallet",
    "区块链与钱包": "blockchain_wallet",
    "区块链与钱包安全": "blockchain_wallet",
    "区块链": "blockchain_wallet",
}

STATUS_VALUES = {
    "NOT_IMPLEMENTED",
    "IN_PROGRESS",
    "IMPLEMENTED",
    "TESTED",
    "VERIFIED",
    "BLOCKED",
}

# 文件监听忽略项（目录名或相对路径片段）
IGNORE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".idea",
    ".vscode",
    "dist",
    "build",
    "evidence",
    ".clinerules",
}
IGNORE_SUFFIXES = (".pyc", ".pyo", ".log", ".tmp", ".swp")
IGNORE_NAME_PREFIXES = (".~", "~$")
IGNORE_RELATIVE_EXACT = {
    "test_database.db",
    "test_database.db-shm",
    "test_database.db-wal",
    "development-monitor/database/monitor.db",
}


def db_path() -> Path:
    return Path(os.environ.get("MONITOR_DB") or DEFAULT_DB)


def matrix_path() -> Path:
    return Path(os.environ.get("MONITOR_MATRIX") or DEFAULT_MATRIX)


def ensure_dirs() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
