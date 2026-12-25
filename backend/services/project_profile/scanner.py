"""静态源码扫描（TASK-PI-001）

允许做的事，只有一件：**读文件**。

明确禁止（本轮批准范围的硬边界，也是本模块的实现前提）：

- 不执行仓库里的任何脚本、不调用 `npm/pip/go/mvn` 等工具；
- 不安装依赖、不启动服务、不构建、不测试、不部署；
- 不联网（唯一的外部命令调用是 `git_reader` 的 4 条只读查询，且路径已校验）；
- 不读取 `node_modules` / `venv` / `dist` / `.git` 等目录，避免把第三方代码算成项目代码；
- 不把任何密钥内容写入结果：命中私钥/密钥样式时只记文件路径与类型，不截取内容。

输出是"可复核的事实"：语言构成、依赖清单、配置文件、入口、模块、静态风险。
每一条风险都带证据路径，没证据就不写。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from backend.services.project_profile import detectors

#: 不参与统计的目录（第三方依赖、构建产物、版本库内部、缓存）
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "venv",
    ".venv",
    "env",
    "dist",
    "build",
    "target",
    "out",
    ".next",
    ".nuxt",
    "vendor",
    "Pods",
    "bin",
    "obj",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
    ".idea",
    ".vscode",
}

LANGUAGE_BY_EXT: Dict[str, str] = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".vue": "Vue",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".cs": "C#",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".hpp": "C++",
    ".swift": "Swift",
    ".m": "Objective-C",
    ".php": "PHP",
    ".rb": "Ruby",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".css": "CSS",
    ".scss": "SCSS",
    ".html": "HTML",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
}

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svg",
    ".pdf", ".zip", ".gz", ".tar", ".7z", ".rar", ".jar", ".war", ".apk",
    ".exe", ".dll", ".so", ".dylib", ".a", ".o", ".class", ".pyc", ".pyd",
    ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".wav", ".mov", ".db", ".sqlite3",
}

SENSITIVE_NAMES = (
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "credentials.json",
    "secrets.yml",
    "secrets.yaml",
)
SENSITIVE_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".jks", ".keystore")

PRIVATE_KEY_MARKERS = (
    "BEGIN RSA PRIVATE KEY",
    "BEGIN OPENSSH PRIVATE KEY",
    "BEGIN PRIVATE KEY",
    "BEGIN EC PRIVATE KEY",
)

#: 只作为"可能硬编码凭据"的提示，命中只记文件与行号，不截内容
SECRET_HINT_RE = re.compile(
    r"(api[_-]?key|access[_-]?key|secret[_-]?key|client[_-]?secret|password|passwd)\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']",
    re.IGNORECASE,
)

MAX_FILES = 4000
MAX_DEPTH = 8
MAX_TEXT_BYTES = 262_144
MAX_CONTENT_CHECKS = 300


def _walk(root: Path, max_files: int = MAX_FILES, max_depth: int = MAX_DEPTH) -> Tuple[List[str], bool]:
    """只读遍历，返回相对路径列表与是否被截断。"""
    files: List[str] = []
    truncated = False
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in __import__("os").walk(str(root), followlinks=False):
        current = Path(dirpath)
        depth = len(current.parts) - root_depth
        if depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS and not name.startswith(".git"))
        for name in sorted(filenames):
            if len(files) >= max_files:
                truncated = True
                break
            files.append(str((current / name).relative_to(root)).replace("\\", "/"))
        if truncated:
            break
    return files, truncated


def _parse_requirements(text: str) -> List[str]:
    packages = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("-"):
            continue
        packages.append(stripped.split("#")[0].strip()[:120])
    return packages[:200]


def _parse_package_json(text: str) -> List[str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    out: List[str] = []
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        block = data.get(key)
        if isinstance(block, dict):
            out.extend(f"{name}@{version}" for name, version in list(block.items())[:200])
    return out[:300]


def _parse_go_mod(text: str) -> List[str]:
    out = []
    in_require = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("require ("):
            in_require = True
            continue
        if in_require and stripped == ")":
            in_require = False
            continue
        if in_require and stripped:
            out.append(stripped[:120])
        elif stripped.startswith("require ") and "(" not in stripped:
            out.append(stripped[len("require "):][:120])
    return out[:200]


def _parse_cargo(text: str) -> List[str]:
    out = []
    in_deps = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_deps = "dependencies" in stripped
            continue
        if in_deps and "=" in stripped and not stripped.startswith("#"):
            out.append(stripped[:120])
    return out[:200]


def _parse_pom(text: str) -> List[str]:
    return [match[:120] for match in re.findall(r"<artifactId>\s*([^<]+?)\s*</artifactId>", text)][:200]


def _parse_gradle(text: str) -> List[str]:
    out = []
    for match in re.finditer(r"(implementation|api|compile)\s*[\(\s][\"']([^\"']+)[\"']", text):
        out.append(match.group(2)[:120])
    return out[:200]


def _read_text(path: Path, limit: int = MAX_TEXT_BYTES) -> Optional[str]:
    try:
        if path.stat().st_size > limit:
            return None
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


DEPENDENCY_FILES = (
    ("requirements.txt", "pip", _parse_requirements),
    ("package.json", "npm", _parse_package_json),
    ("go.mod", "go modules", _parse_go_mod),
    ("Cargo.toml", "cargo", _parse_cargo),
    ("pom.xml", "maven", _parse_pom),
    ("build.gradle", "gradle", _parse_gradle),
    ("build.gradle.kts", "gradle", _parse_gradle),
)

CONFIG_FILES = (
    ".env.example",
    ".gitignore",
    "Dockerfile",
    "docker-compose.yml",
    "compose.yaml",
    "tsconfig.json",
    "vite.config.ts",
    "vite.config.js",
    "next.config.js",
    "next.config.mjs",
    "pyproject.toml",
    "setup.cfg",
    "pytest.ini",
    ".eslintrc",
    ".eslintrc.json",
    "eslint.config.js",
    "jest.config.js",
    "vitest.config.ts",
    "manifest.json",
    "AndroidManifest.xml",
    "Info.plist",
    "Podfile",
    "nginx.conf",
    "karma.conf.js",
)

CONFIG_SUFFIXES = (".yml", ".yaml", ".toml", ".ini", ".conf", ".properties")


def _languages(files: Iterable[str]) -> List[Dict[str, object]]:
    counter: Dict[str, int] = {}
    for rel in files:
        ext = Path(rel).suffix.lower()
        if ext in BINARY_EXTS:
            continue
        language = LANGUAGE_BY_EXT.get(ext)
        if language:
            counter[language] = counter.get(language, 0) + 1
    total = sum(counter.values()) or 1
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return [
        {"name": name, "files": count, "share": round(count / total, 3)}
        for name, count in ordered[:12]
    ]


def _manifest_paths(files: List[str], names: Iterable[str], max_depth: int = 2) -> List[str]:
    """按文件名找清单，最多向下 `max_depth` 层（覆盖 backend/、frontend/ 这类单仓库多子项目布局）。"""
    wanted = set(names)
    hits = [
        rel
        for rel in files
        if Path(rel).name in wanted and rel.count("/") <= max_depth
    ]
    hits.sort(key=lambda rel: (rel.count("/"), rel))
    return hits


def _dependencies(root: Path, files: List[str]) -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    by_name = {name: (manager, parser) for name, manager, parser in DEPENDENCY_FILES}
    for rel in _manifest_paths(files, by_name.keys()):
        manager, parser = by_name[Path(rel).name]
        text = _read_text(root / rel)
        if text is None:
            out.append({"manager": manager, "file": rel, "count": None, "packages": [], "note": "文件过大，未解析"})
            continue
        packages = parser(text)
        out.append({"manager": manager, "file": rel, "count": len(packages), "packages": packages[:80]})
    return out


def _configs(files: List[str]) -> List[str]:
    out = list(_manifest_paths(files, CONFIG_FILES))
    for rel in files:
        if rel.count("/") == 0 and rel.endswith(CONFIG_SUFFIXES) and rel not in out:
            out.append(rel)
    return sorted(set(out))[:40]


def _entrypoints(root: Path, files: List[str]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    present = set(files)

    def add(kind: str, rel: str, note: str = "") -> None:
        if any(item["path"] == rel for item in found):
            return
        found.append({"kind": kind, "path": rel, "note": note})

    for rel in ("main.py", "__main__.py", "manage.py", "app.py", "wsgi.py", "asgi.py", "run.py"):
        if rel in present:
            add("python", rel)
    if "src/main.rs" in present:
        add("rust", "src/main.rs")
    if "main.go" in present:
        add("go", "main.go")
    for rel in files:
        if rel.startswith("cmd/") and rel.endswith("/main.go"):
            add("go", rel)
        elif rel.endswith("Program.cs") and not rel.startswith("obj/"):
            add("dotnet", rel)
        elif rel.endswith("Application.java"):
            add("java", rel)
    for rel in ("index.js", "index.ts", "src/main.ts", "src/main.tsx", "src/index.tsx", "src/index.ts"):
        if rel in present:
            add("web", rel)
    if "manifest.json" in present:
        add("browser_extension", "manifest.json")
    if "AndroidManifest.xml" in present:
        add("android", "AndroidManifest.xml")
    if "Info.plist" in present:
        add("ios", "Info.plist")
    if "package.json" in present:
        for rel in _manifest_paths(files, ("package.json",), max_depth=1):
            text = _read_text(root / rel)
            if not text:
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = {}
            main = data.get("main") if isinstance(data, dict) else None
            if isinstance(main, str):
                target = main if main in present else f"{Path(rel).parent.as_posix().strip('./')}/{main}".lstrip("/")
                add("node", target, f"{rel} main")
            scripts = data.get("scripts") if isinstance(data, dict) else None
            if isinstance(scripts, dict):
                for key in ("dev", "start", "build"):
                    if key in scripts:
                        add("script", f"npm run {key}（{rel}）", "package.json scripts（仅提示，未执行）")
    return found[:20]


def _modules(files: List[str]) -> List[Dict[str, object]]:
    counts: Dict[str, int] = {}
    for rel in files:
        if "/" not in rel:
            continue
        top = rel.split("/", 1)[0]
        counts[top] = counts.get(top, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:20]
    return [{"name": name, "files": count} for name, count in ordered]


def _risks(root: Path, files: List[str]) -> List[Dict[str, object]]:
    risks: List[Dict[str, object]] = []
    present = set(files)

    sensitive = [
        rel
        for rel in files
        if Path(rel).name.lower() in SENSITIVE_NAMES
        or Path(rel).name.lower().endswith(SENSITIVE_SUFFIXES)
    ]
    if sensitive:
        risks.append(
            {
                "type": "sensitive_file_committed",
                "severity": "high",
                "count": len(sensitive),
                "evidence": sensitive[:10],
                "note": "仓库内存在密钥/凭据类文件（仅列路径，未读取内容）",
            }
        )

    root_files = {rel for rel in files if "/" not in rel}
    if ".gitignore" not in root_files and sensitive:
        risks.append(
            {
                "type": "missing_gitignore",
                "severity": "medium",
                "count": 1,
                "evidence": [],
                "note": "存在敏感文件但仓库根目录缺少 .gitignore",
            }
        )

    for rel in _manifest_paths(files, ("package.json",), max_depth=1):
        text = _read_text(root / rel)
        if not text:
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = {}
        scripts = data.get("scripts") if isinstance(data, dict) else None
        if isinstance(scripts, dict):
            lifecycle = [key for key in ("preinstall", "postinstall", "prepare") if key in scripts]
            if lifecycle:
                risks.append(
                    {
                        "type": "npm_lifecycle_script",
                        "severity": "medium",
                        "count": len(lifecycle),
                        "evidence": [f"{rel} scripts.{key}" for key in lifecycle],
                        "note": "存在安装期脚本；安装依赖时会执行代码，本平台不执行、仅提示",
                    }
                )

    for rel in _manifest_paths(files, ("Dockerfile",), max_depth=2):
        text = _read_text(root / rel)
        if text is None:
            continue
        has_user = any(line.strip().upper().startswith("USER ") for line in text.splitlines())
        if not has_user:
            risks.append(
                {
                    "type": "docker_no_user",
                    "severity": "medium",
                    "count": 1,
                    "evidence": [rel],
                    "note": "Dockerfile 未声明 USER，默认以 root 运行",
                }
            )

    checked = 0
    key_hits: List[str] = []
    secret_hits: List[Dict[str, object]] = []
    for rel in files:
        if checked >= MAX_CONTENT_CHECKS:
            break
        ext = Path(rel).suffix.lower()
        if ext in BINARY_EXTS:
            continue
        text = _read_text(root / rel)
        if text is None:
            continue
        checked += 1
        if any(marker in text for marker in PRIVATE_KEY_MARKERS):
            key_hits.append(rel)
            continue
        match = SECRET_HINT_RE.search(text)
        if match:
            line_no = text[: match.start()].count("\n") + 1
            secret_hits.append({"file": rel, "line": line_no, "kind": match.group(1).lower()})
    if key_hits:
        risks.append(
            {
                "type": "private_key_material",
                "severity": "high",
                "count": len(key_hits),
                "evidence": key_hits[:10],
                "note": "文件内含私钥块（只记录路径，未截取内容）",
            }
        )
    if secret_hits:
        risks.append(
            {
                "type": "hardcoded_secret_hint",
                "severity": "medium",
                "count": len(secret_hits),
                "evidence": [f"{item['file']}:{item['line']}" for item in secret_hits[:10]],
                "note": "疑似硬编码凭据（只记录位置，未截取内容）",
            }
        )
    return risks


def scan_source(raw_path: Optional[str], *, max_files: int = MAX_FILES) -> Dict[str, object]:
    """执行一次静态扫描；返回结构化结果（不落库，由 profile 服务负责持久化）。"""
    from backend.services.project_profile import git_reader

    started = datetime.now(timezone.utc)
    try:
        root = git_reader.validate_repo_path(raw_path)
    except ValueError as exc:
        return {
            "status": "BLOCKED",
            "error": str(exc),
            "started_at": started.isoformat(),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    files, truncated = _walk(root, max_files=max_files)
    hits = detectors.detect(root)
    summary = detectors.summarize(hits)
    git = git_reader.read_git_info(str(root), max_files=200)

    result = {
        "status": "SUCCEEDED",
        "source_path": str(root),
        "file_total": len(files),
        "truncated": truncated,
        "languages": _languages(files),
        "dependencies": _dependencies(root, files),
        "configs": _configs(files),
        "entrypoints": _entrypoints(root, files),
        "modules": _modules(files),
        "risks": _risks(root, files),
        "tech_stack": summary.get("tech_stack"),
        "primary_kind": summary.get("primary_kind"),
        "build_hint": summary.get("build_hint"),
        "run_hint": summary.get("run_hint"),
        "git": {
            "available": git.available,
            "branch": git.branch,
            "commit_sha": git.commit_sha,
            "commit_subject": git.commit_subject,
            "commit_time": git.commit_time,
            "dirty": git.dirty,
            "file_total": git.file_total,
            "error": git.error,
        },
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    if not hits:
        result["status"] = "SUCCEEDED"
        result["note"] = "未识别出已知项目类型，需人工补录技术栈"
    return result
