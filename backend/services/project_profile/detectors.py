"""静态技术栈识别（TASK-PI-001）

只根据"文件是否存在 / 文件名与后缀 / 清单文件内容"判断，不运行任何程序、
不联网、不安装依赖。识别不到就报低置信度并要求人工补录，不猜。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

#: 类型定义：kind -> 判定锚点（任一命中即可）与清单文件
PROJECT_KINDS: Tuple[str, ...] = (
    "browser_extension",
    "python",
    "node",
    "web_frontend",
    "java",
    "go",
    "rust",
    "android",
    "ios",
    "windows_desktop",
    "docker",
)

KIND_LABELS: Dict[str, str] = {
    "browser_extension": "浏览器扩展",
    "python": "Python 项目",
    "node": "Node.js 项目",
    "web_frontend": "React/Vue 前端项目",
    "java": "Java 项目",
    "go": "Go 项目",
    "rust": "Rust 项目",
    "android": "Android 项目",
    "ios": "iOS 项目",
    "windows_desktop": "Windows 桌面项目",
    "docker": "Docker 项目",
}

#: 构建 / 运行提示（只是建议值，不自动执行）
KIND_HINTS: Dict[str, Tuple[Optional[str], Optional[str]]] = {
    "browser_extension": ("无构建命令（加载已解压扩展）", "在浏览器加载已解压的扩展目录"),
    "python": ("python -m pip install -r requirements.txt", "python -m <package>"),
    "node": ("npm run build", "npm start"),
    "web_frontend": ("npm run build", "npm run dev"),
    "java": ("mvn -q package 或 ./gradlew build", "java -jar <jar>"),
    "go": ("go build ./...", "go run ./cmd/..."),
    "rust": ("cargo build", "cargo run"),
    "android": ("./gradlew assembleDebug", "adb install <apk>"),
    "ios": ("xcodebuild -scheme <scheme> build", "在模拟器/真机运行"),
    "windows_desktop": ("msbuild <solution>.sln", "运行生成的 exe"),
    "docker": ("docker build .", "docker compose up"),
}

WEB_FRAMEWORK_DEPS = (
    "react",
    "react-dom",
    "vue",
    "next",
    "nuxt",
    "svelte",
    "@angular/core",
    "vite",
    "webpack",
)


def _names(path: Path, limit: int = 4000) -> Set[str]:
    """浅层收集文件名集合（用于存在性判定，不递归过深）。"""
    found: Set[str] = set()
    for index, child in enumerate(path.iterdir()):
        if index >= limit:
            break
        found.add(child.name)
    return found


def _has_suffix(names: Set[str], suffixes: Tuple[str, ...]) -> bool:
    return any(name.endswith(suffixes) for name in names)


def _package_json_deps(path: Path) -> Dict[str, object]:
    file = path / "package.json"
    if not file.is_file():
        return {}
    try:
        raw = file.read_text(encoding="utf-8", errors="ignore")[:200_000]
        data = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    deps: Dict[str, str] = {}
    for key in ("dependencies", "devDependencies"):
        block = data.get(key)
        if isinstance(block, dict):
            for name, version in list(block.items())[:200]:
                deps[str(name)] = str(version)
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    return {"deps": deps, "scripts": {str(k): str(v) for k, v in list(scripts.items())[:30]}}


def detect(path: Path) -> List[Dict[str, object]]:
    """返回命中列表：`[{kind, label, confidence, evidence, hints}]`。"""
    names = _names(path)
    lowered = {name.lower() for name in names}
    pkg = _package_json_deps(path)
    deps = pkg.get("deps") or {}
    dep_names = {str(name).lower() for name in deps} if isinstance(deps, dict) else set()

    hits: List[Dict[str, object]] = []

    def add(kind: str, confidence: float, evidence: List[str]) -> None:
        build, run = KIND_HINTS.get(kind, (None, None))
        hits.append(
            {
                "kind": kind,
                "label": KIND_LABELS.get(kind, kind),
                "confidence": round(confidence, 2),
                "evidence": evidence[:6],
                "build_hint": build,
                "run_hint": run,
            }
        )

    if "manifest.json" in lowered:
        add("browser_extension", 0.9, ["manifest.json"])

    py_marks = [n for n in ("requirements.txt", "pyproject.toml", "setup.py", "pipfile") if n in lowered]
    if py_marks or _has_suffix(lowered, (".py",)):
        add("python", 0.85 if py_marks else 0.6, py_marks or ["*.py"])

    if "package.json" in lowered:
        web_dep = sorted(dep_names & set(WEB_FRAMEWORK_DEPS))
        web_marks = [n for n in ("vite.config.ts", "vite.config.js", "next.config.js", "next.config.mjs", "vue.config.js") if n in lowered]
        if web_dep or web_marks:
            add("web_frontend", 0.9, [f"deps:{d}" for d in web_dep[:3]] + web_marks)
        else:
            add("node", 0.85, ["package.json"])

    if "pom.xml" in lowered:
        add("java", 0.9, ["pom.xml"])
    elif "build.gradle" in lowered or "build.gradle.kts" in lowered:
        is_android = "androidmanifest.xml" in lowered or "settings.gradle" in lowered and "app" in lowered
        add("android" if is_android else "java", 0.9 if is_android else 0.8, ["build.gradle"])

    if "go.mod" in lowered:
        add("go", 0.95, ["go.mod"])

    if "cargo.toml" in lowered:
        add("rust", 0.95, ["Cargo.toml"])

    if "androidmanifest.xml" in lowered and not any(h["kind"] == "android" for h in hits):
        add("android", 0.9, ["AndroidManifest.xml"])

    ios_marks = [n for n in names if n.endswith((".xcodeproj", ".xcworkspace"))]
    if ios_marks or "podfile" in lowered or "package.swift" in lowered:
        add("ios", 0.85, ios_marks[:2] or [n for n in ("Podfile", "Package.swift") if n in names])

    if _has_suffix(lowered, (".sln",)) or _has_suffix(lowered, (".csproj", ".vcxproj", ".fsproj")):
        add("windows_desktop", 0.8, [n for n in names if n.endswith((".sln", ".csproj", ".vcxproj", ".fsproj"))][:3])

    if "dockerfile" in lowered or "docker-compose.yml" in lowered or "compose.yaml" in lowered:
        add("docker", 0.8, [n for n in names if n.lower() in {"dockerfile", "docker-compose.yml", "compose.yaml"}])

    # 置信度排序，多语言项目自然表现为多个命中
    hits.sort(key=lambda item: (-float(item["confidence"]), str(item["kind"])))
    return hits


def summarize(hits: List[Dict[str, object]]) -> Dict[str, object]:
    """把命中列表压成档案需要的结构：主类型 + 技术栈列表 + 提示。"""
    if not hits:
        return {
            "primary_kind": None,
            "tech_stack": [],
            "build_hint": None,
            "run_hint": None,
            "mixed": False,
        }
    primary = hits[0]
    return {
        "primary_kind": primary["kind"],
        "primary_label": primary["label"],
        "tech_stack": [
            {
                "kind": item["kind"],
                "label": item["label"],
                "confidence": item["confidence"],
                "evidence": item["evidence"],
            }
            for item in hits
        ],
        "build_hint": primary.get("build_hint"),
        "run_hint": primary.get("run_hint"),
        "mixed": len(hits) > 1,
    }
