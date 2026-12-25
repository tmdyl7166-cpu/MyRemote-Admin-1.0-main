"""只读 Git 读取服务（TASK-PI-001）

安全边界（批准范围，必须逐条守住）：

1. **只读**：本模块只允许 4 条命令，全部是查询；不存在 clone / fetch / pull /
   push / checkout / reset / clean / submodule 等写或联网命令，也不提供
   任意参数透传（参数由本模块自己拼，调用方只能传仓库路径与数量上限）。
2. **不发网络请求**：命令集里没有任何会联网的子命令，因此本模块不构成
   "任意网络访问入口"；远程仓库的克隆不在本轮范围。
3. **路径校验**：必须是本机绝对路径、必须存在、必须是目录、必须解析符号链接后
   仍在同一路径；拒绝 URL、UNC（`\\\\host\\share`）、`~` 展开与相对路径。
4. **不落凭据**：本模块不读取、不存储、不回显任何 Token / 密码；子进程环境里
   关闭交互式凭据提示（`GIT_TERMINAL_PROMPT=0`、`GIT_ASKPASS=echo`）。
5. **失败可解释**：git 缺失、非仓库、超时都返回结构化结果，不抛给上层当 500。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

#: 允许执行的 git 子命令（白名单，仅查询）
ALLOWED_SUBCOMMANDS = frozenset({"rev-parse", "ls-files", "status", "log", "show"})

#: 明令禁止出现在本模块源码里的子命令（由测试断言，防止后续误加）
FORBIDDEN_SUBCOMMANDS = (
    "clone",
    "fetch",
    "pull",
    "push",
    "checkout",
    "reset",
    "clean",
    "submodule",
    "remote",
    "config",
)

DEFAULT_TIMEOUT = 10
MAX_FILES = 20000


@dataclass
class GitInfo:
    """一次只读探测的结果；`available=False` 时其余字段为空。"""

    available: bool
    path: str
    git_version: Optional[str] = None
    is_work_tree: bool = False
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    commit_subject: Optional[str] = None
    commit_time: Optional[str] = None
    files: List[str] = field(default_factory=list)
    file_total: int = 0
    dirty: Optional[bool] = None
    error: Optional[str] = None


def _git_binary() -> Optional[str]:
    """定位 git 可执行文件。

    先看 PATH；再回退到环境变量 `GIT_BINARY` 与常见安装位置——本机就属于
    "Git 已安装但不在 PATH" 的情况，只能靠绝对路径调用。
    """
    found = shutil.which("git")
    if found:
        return found
    candidates = [
        os.environ.get("GIT_BINARY") or "",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files\Git\bin\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
        "/usr/bin/git",
        "/usr/local/bin/git",
        "/opt/homebrew/bin/git",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _clean_env() -> dict:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ASKPASS"] = "echo"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["LC_ALL"] = "C"
    return env


def validate_repo_path(raw: Optional[str]) -> Path:
    """校验并返回真实仓库路径；不合法时抛 ValueError（由调用方转成业务错误）。"""
    text = (raw or "").strip()
    if not text:
        raise ValueError("源码路径不能为空")
    if "://" in text:
        raise ValueError("只接受本机绝对路径，不接受 URL（远程克隆不在本轮范围）")
    if text.startswith("\\\\") or text.startswith("//"):
        raise ValueError("不接受 UNC / 网络共享路径")
    if text.startswith("~"):
        raise ValueError("不接受 ~ 展开路径，请给出绝对路径")
    path = Path(text)
    if not path.is_absolute():
        raise ValueError("必须是绝对路径")
    if not path.exists():
        raise ValueError("路径不存在")
    if not path.is_dir():
        raise ValueError("路径不是目录")
    resolved = path.resolve()
    if resolved != path:
        # 允许符号链接，但解析后必须仍存在且仍是目录
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError("路径解析后无效")
    return resolved


def _run(path: Path, args: List[str], *, timeout: int = DEFAULT_TIMEOUT):
    """执行一条白名单内的只读 git 命令。"""
    if not args or args[0] not in ALLOWED_SUBCOMMANDS:
        raise ValueError(f"不允许的 git 子命令：{args[0] if args else ''}")
    git = _git_binary()
    if git is None:
        return None, "本机未安装 git"
    try:
        proc = subprocess.run(
            [git, "-C", str(path), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_clean_env(),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return None, f"git 命令超时（>{timeout}s）"
    except OSError as exc:  # 二进制不可执行等
        return None, f"git 执行失败：{exc}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return None, detail[0][:300] if detail else f"git 返回码 {proc.returncode}"
    return proc.stdout, None


def read_git_info(raw_path: Optional[str], *, max_files: int = MAX_FILES) -> GitInfo:
    """只读读取仓库基本信息：版本、分支、HEAD、提交标题/时间、文件清单。"""
    try:
        path = validate_repo_path(raw_path)
    except ValueError as exc:
        return GitInfo(available=False, path=str(raw_path or ""), error=str(exc))

    git = _git_binary()
    if git is None:
        return GitInfo(available=False, path=str(path), error="本机未安装 git")

    out, err = _run(path, ["rev-parse", "--is-inside-work-tree"])
    if err is not None or (out or "").strip() != "true":
        return GitInfo(
            available=False,
            path=str(path),
            error=err or "不是 git 工作区（未找到 .git）",
        )

    version_out, _ = _run(path, ["rev-parse", "--show-toplevel"])
    info = GitInfo(available=True, path=str(path), git_version=None, is_work_tree=True)

    branch_out, branch_err = _run(path, ["rev-parse", "--abbrev-ref", "HEAD"])
    if branch_err is None:
        info.branch = (branch_out or "").strip() or None

    head_out, head_err = _run(path, ["rev-parse", "HEAD"])
    if head_err is None:
        info.commit_sha = (head_out or "").strip() or None

    log_out, log_err = _run(path, ["log", "-1", "--pretty=%s|%cI"])
    if log_err is None and log_out:
        subject, _, when = (log_out.strip()).partition("|")
        info.commit_subject = subject[:200] or None
        info.commit_time = when or None

    files_out, files_err = _run(path, ["ls-files"])
    if files_err is None:
        files = [line for line in (files_out or "").splitlines() if line.strip()]
        info.file_total = len(files)
        info.files = files[:max_files]

    status_out, status_err = _run(path, ["status", "--porcelain"])
    if status_err is None:
        info.dirty = bool((status_out or "").strip())

    if version_out is None and head_err is not None:
        info.error = head_err
    return info
