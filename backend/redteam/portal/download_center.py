"""下载中心：只列出真实存在的构建产物，没有就如实说"未构建"。

约定：客户端产物放在仓库 `clients/<os>/dist/` 下，文件名必须是指定后缀。
这里不做任何伪造链接 —— 文件不存在时 `available=false`，前端显示构建命令。
"""
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[3]
CLIENTS_ROOT = REPO_ROOT / "clients"

# os_family -> (展示名, 期望后缀, 构建命令)
ARTIFACTS = {
    "ios": ("iOS Security Agent", (".ipa", ".plist"), "在 macOS 上用 Xcode 归档导出 .ipa 后放到 clients/ios/dist/"),
    "android": ("Android Security Agent", (".apk",), "构建 APK 后放到 clients/android/dist/，例如 gradlew assembleDebug"),
    "windows": ("Windows Security Agent", (".exe", ".msi", ".zip", ".py"), "Windows 上打包含 agents 目录后放到 clients/windows/dist/"),
}


def _find(os_family: str) -> Optional[Path]:
    """先看 dist/，没有再看平台目录本身（单文件脚本型代理直接放在平台目录里）。"""
    suffixes = ARTIFACTS[os_family][1]
    for folder in (CLIENTS_ROOT / os_family / "dist", CLIENTS_ROOT / os_family):
        if not folder.is_dir():
            continue
        files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in suffixes)
        if files:
            return files[0]
    return None


def catalog() -> Dict[str, List[Dict[str, object]]]:
    items: List[Dict[str, object]] = []
    for os_family, (label, suffixes, build_hint) in ARTIFACTS.items():
        path = _find(os_family)
        items.append(
            {
                "os_family": os_family,
                "label": label,
                "available": path is not None,
                "filename": path.name if path else None,
                "size_bytes": path.stat().st_size if path else None,
                "download_path": f"/api/v1/redteam/portal/download/{os_family}" if path else None,
                "accepted_suffixes": list(suffixes),
                "build_hint": build_hint,
            }
        )
    return {"items": items, "clients_root": str(CLIENTS_ROOT)}


def artifact_path(os_family: str) -> Optional[Path]:
    if os_family not in ARTIFACTS:
        return None
    return _find(os_family)
