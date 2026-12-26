"""模型文件受控存储服务（TASK-LOCAL-AI-P3-001 / P3A-04）

安全约束：
- 模型文件必须位于配置的 MODEL_STORAGE_ROOT 且该目录不得位于 Git 仓库工作树内；
- 对外只接受相对存储引用（storage_ref），拒绝绝对路径、盘符、反斜杠、`..` 段、控制字符；
- 解析后必须仍在根目录内，并拒绝符号链接（防符号链接逃逸）；
- 只接受 GGUF 格式并校验最小 GGUF 头结构、大小上限、SHA-256；
- 错误信息不回显系统绝对路径或根目录路径。
"""
from __future__ import annotations

import hashlib
import os
import re
import stat
import struct
from dataclasses import dataclass, asdict
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Optional

from backend.core.config import settings

_REPO_ROOT = Path(__file__).resolve().parents[3]
_GGUF_MAGIC = b"GGUF"
_GGUF_MIN_HEADER_BYTES = 24
_GGUF_SUPPORTED_VERSIONS = (1, 2, 3)
_FORBIDDEN_SEGMENT_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_SAFE_HASH = re.compile(r"^[0-9a-fA-F]{64}$")
_READ_CHUNK = 1024 * 1024


class ModelStorageError(RuntimeError):
    """存储层错误；message 不包含系统绝对路径。"""

    def __init__(self, code: str, message: str, http_status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


@dataclass(frozen=True)
class ModelFileInfo:
    storage_ref: str
    file_name: str
    file_size: int
    sha256: str
    format: str
    format_version: int
    tensor_count: int
    metadata_count: int

    def to_public_dict(self) -> dict[str, Any]:
        return asdict(self)


class ModelStorageService:
    """模型文件注册、路径校验、格式/哈希校验与目录扫描。"""

    def __init__(
        self,
        root: Path,
        *,
        max_file_bytes: int = 200 * 1024 * 1024 * 1024,
        scan_max_files: int = 500,
        repo_root: Optional[Path] = None,
    ) -> None:
        self.root = Path(root).expanduser().resolve()
        self.max_file_bytes = int(max_file_bytes)
        self.scan_max_files = int(scan_max_files)
        self.repo_root = (repo_root or _REPO_ROOT).expanduser().resolve()

    @classmethod
    def from_settings(cls, settings_obj: Any = None) -> "ModelStorageService":
        s = settings_obj or settings
        return cls(
            s.model_storage_path,
            max_file_bytes=int(s.MODEL_MAX_FILE_BYTES),
            scan_max_files=int(s.MODEL_SCAN_MAX_FILES),
        )

    # ------------------------------------------------------------------ root
    def _assert_root_outside_repo(self) -> None:
        try:
            self.root.relative_to(self.repo_root)
        except ValueError:
            return
        raise ModelStorageError(
            "MODEL_STORAGE_UNSAFE",
            "模型存储根目录不得位于 Git 仓库工作树内，请将 MODEL_STORAGE_ROOT 配置到仓库外目录",
            503,
        )

    def ensure_root(self) -> Path:
        self._assert_root_outside_repo()
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            raise ModelStorageError(
                "MODEL_STORAGE_UNAVAILABLE", "模型存储目录不可用或无法创建", 503
            ) from exc
        if not self.root.is_dir():
            raise ModelStorageError("MODEL_STORAGE_UNAVAILABLE", "模型存储目录不可用", 503)
        return self.root

    def public_root_status(self) -> dict[str, Any]:
        """只返回配置/可用性，不暴露系统绝对路径。"""
        try:
            self._assert_root_outside_repo()
        except ModelStorageError as exc:
            return {"configured": True, "available": False, "error_code": exc.code, "detail": exc.message}
        return {
            "configured": True,
            "available": self.root.is_dir() and os.access(self.root, os.R_OK | os.W_OK),
            "error_code": None,
            "detail": "模型存储根目录已配置在仓库外" if self.root.is_dir() else "模型存储目录尚未创建（首次写入/扫描时创建）",
        }

    # ------------------------------------------------------------------ path
    def normalize_storage_ref(self, storage_ref: str) -> str:
        if not isinstance(storage_ref, str):
            raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用必须是字符串", 422)
        ref = storage_ref
        if not ref or len(ref) > 512:
            raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用为空或过长", 422)
        if ref != ref.strip() or "\x00" in ref:
            raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用包含非法空白或控制字符", 422)
        if "\\" in ref:
            raise ModelStorageError("MODEL_PATH_TRAVERSAL", "模型存储引用必须使用相对 POSIX 路径，禁止反斜杠", 422)
        if ref.startswith("/"):
            raise ModelStorageError("MODEL_PATH_TRAVERSAL", "禁止使用绝对路径或根路径访问模型文件", 422)
        if re.match(r"^[A-Za-z]:", ref):
            raise ModelStorageError("MODEL_PATH_TRAVERSAL", "禁止使用盘符绝对路径访问模型文件", 422)
        pure = PurePosixPath(ref)
        if pure.is_absolute():
            raise ModelStorageError("MODEL_PATH_TRAVERSAL", "禁止使用绝对路径访问模型文件", 422)
        parts = pure.parts
        if not parts or any(part in ("", ".", "..") for part in parts):
            raise ModelStorageError("MODEL_PATH_TRAVERSAL", "模型存储引用包含非法路径段（如 ..）", 422)
        for part in parts:
            if _FORBIDDEN_SEGMENT_CHARS.search(part) or part.endswith(".") or part.endswith(" "):
                raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用包含非法字符或结尾空白/点", 422)
        if len(parts) > 16:
            raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用目录层级过深", 422)
        normalized = "/".join(parts)
        if len(normalized) > 512:
            raise ModelStorageError("MODEL_PATH_INVALID", "模型存储引用过长", 422)
        return normalized

    def _resolve_existing_file(self, storage_ref: str) -> tuple[str, Path]:
        normalized = self.normalize_storage_ref(storage_ref)
        root = self.ensure_root()
        parts = PurePosixPath(normalized).parts
        # 逐段检查：拒绝任何符号链接（包括指向根目录内的链接），从根源避免逃逸/歧义
        current = root
        for index, part in enumerate(parts):
            current = current / part
            try:
                st = os.lstat(current)
            except FileNotFoundError as exc:
                raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件不存在", 404) from exc
            except OSError as exc:
                raise ModelStorageError("MODEL_STORAGE_UNAVAILABLE", "无法访问模型存储目录", 503) from exc
            if stat.S_ISLNK(st.st_mode):
                raise ModelStorageError("MODEL_SYMLINK_ESCAPE", "禁止通过符号链接访问模型文件", 422)
            if index < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
                raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件路径无效", 404)
        try:
            resolved = current.resolve(strict=True)
        except FileNotFoundError as exc:
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件不存在", 404) from exc
        except OSError as exc:
            raise ModelStorageError("MODEL_STORAGE_UNAVAILABLE", "无法解析模型文件路径", 503) from exc
        if resolved == root or root not in resolved.parents:
            raise ModelStorageError("MODEL_SYMLINK_ESCAPE", "模型文件路径越出受控存储目录", 422)
        try:
            mode = os.lstat(resolved).st_mode
        except OSError as exc:
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件不存在", 404) from exc
        if stat.S_ISLNK(mode):
            raise ModelStorageError("MODEL_SYMLINK_ESCAPE", "禁止通过符号链接访问模型文件", 422)
        if not stat.S_ISREG(mode):
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型存储引用不是普通文件", 404)
        return normalized, resolved

    # ------------------------------------------------------------------ gguf
    @staticmethod
    def _parse_gguf_header(path: Path) -> tuple[int, int, int]:
        try:
            with path.open("rb") as handle:
                header = handle.read(_GGUF_MIN_HEADER_BYTES)
        except OSError as exc:
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件无法读取", 404) from exc
        if len(header) < _GGUF_MIN_HEADER_BYTES:
            raise ModelStorageError("MODEL_FILE_CORRUPT", "GGUF 文件损坏：文件长度不足以包含完整文件头", 422)
        magic, version, tensor_count, metadata_count = struct.unpack("<4sIQQ", header)
        if magic != _GGUF_MAGIC:
            raise ModelStorageError("MODEL_FORMAT_UNSUPPORTED", "不支持的文件格式：仅支持 GGUF 魔数文件", 422)
        if version not in _GGUF_SUPPORTED_VERSIONS:
            raise ModelStorageError("MODEL_FORMAT_UNSUPPORTED", "GGUF 版本不受支持", 422)
        return int(version), int(tensor_count), int(metadata_count)

    @staticmethod
    def _compute_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        try:
            with path.open("rb") as handle:
                while True:
                    chunk = handle.read(_READ_CHUNK)
                    if not chunk:
                        break
                    digest.update(chunk)
        except OSError as exc:
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件无法读取", 404) from exc
        return digest.hexdigest()

    def describe_file(self, storage_ref: str, expected_sha256: Optional[str] = None) -> ModelFileInfo:
        normalized, path = self._resolve_existing_file(storage_ref)
        file_name = PurePosixPath(normalized).name
        if not file_name.lower().endswith(".gguf"):
            raise ModelStorageError("MODEL_FORMAT_UNSUPPORTED", "不支持的文件格式：仅支持 .gguf 文件", 422)
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise ModelStorageError("MODEL_FILE_NOT_FOUND", "模型文件无法读取", 404) from exc
        if size < _GGUF_MIN_HEADER_BYTES:
            raise ModelStorageError("MODEL_FILE_CORRUPT", "GGUF 文件损坏：文件过小", 422)
        if size > self.max_file_bytes:
            raise ModelStorageError("MODEL_FILE_TOO_LARGE", "模型文件大小超过配置上限", 413)
        version, tensor_count, metadata_count = self._parse_gguf_header(path)
        digest = self._compute_sha256(path)
        if expected_sha256 is not None:
            expected = (expected_sha256 or "").strip().lower()
            if not _SAFE_HASH.fullmatch(expected):
                raise ModelStorageError("MODEL_HASH_INVALID", "期望的 SHA-256 格式无效", 422)
            if digest != expected:
                raise ModelStorageError("MODEL_HASH_MISMATCH", "模型文件 SHA-256 校验不一致", 422)
        return ModelFileInfo(
            storage_ref=normalized,
            file_name=file_name,
            file_size=size,
            sha256=digest,
            format="GGUF",
            format_version=version,
            tensor_count=tensor_count,
            metadata_count=metadata_count,
        )

    def verify_registered(
        self,
        storage_ref: str,
        *,
        expected_sha256: str,
        expected_size: Optional[int] = None,
    ) -> ModelFileInfo:
        info = self.describe_file(storage_ref, expected_sha256=expected_sha256)
        if expected_size is not None and int(expected_size) != info.file_size:
            raise ModelStorageError("MODEL_FILE_CORRUPT", "模型文件大小与登记信息不一致", 422)
        return info

    def resolve_for_runtime(self, storage_ref: str, *, expected_sha256: str, expected_size: Optional[int] = None) -> Path:
        """内部使用：校验后返回绝对路径（不得出现在 API 响应/错误/审计中）。"""
        info = self.verify_registered(storage_ref, expected_sha256=expected_sha256, expected_size=expected_size)
        _normalized, path = self._resolve_existing_file(info.storage_ref)
        return path

    def classify_error_code(self, exc: ModelStorageError) -> str:
        if exc.code in ("MODEL_FILE_NOT_FOUND",):
            return "MISSING"
        if exc.code in ("MODEL_FILE_CORRUPT", "MODEL_HASH_MISMATCH"):
            return "CORRUPT"
        return "ERROR"

    # ------------------------------------------------------------------ scan
    def scan(self, known_hashes: Optional[dict[str, dict[str, Any]]] = None) -> dict[str, Any]:
        """只读扫描受控根目录下的 .gguf 文件；不跟随符号链接，不返回绝对路径。"""
        known = known_hashes or {}
        try:
            root = self.ensure_root()
        except ModelStorageError as exc:
            return {
                "storage_available": False,
                "error_code": exc.code,
                "detail": exc.message,
                "items": [],
                "truncated": False,
                "scanned_at": None,
            }
        items: list[dict[str, Any]] = []
        truncated = False
        skipped_symlinks = 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            kept_dirs = []
            for dirname in dirnames:
                full = Path(dirpath) / dirname
                if full.is_symlink():
                    skipped_symlinks += 1
                    continue
                kept_dirs.append(dirname)
            dirnames[:] = kept_dirs
            for filename in sorted(filenames):
                if not filename.lower().endswith(".gguf"):
                    continue
                full = Path(dirpath) / filename
                if full.is_symlink():
                    skipped_symlinks += 1
                    continue
                if len(items) >= self.scan_max_files:
                    truncated = True
                    break
                rel = full.relative_to(root).as_posix()
                item: dict[str, Any] = {
                    "storage_ref": rel,
                    "file_name": filename,
                    "file_size": None,
                    "sha256": None,
                    "format": "GGUF",
                    "format_version": None,
                    "tensor_count": None,
                    "metadata_count": None,
                    "supported": False,
                    "valid": False,
                    "registered": False,
                    "duplicate": False,
                    "duplicate_of": None,
                    "error_code": None,
                    "error_message": None,
                }
                try:
                    info = self.describe_file(rel)
                    item.update(
                        {
                            "file_size": info.file_size,
                            "sha256": info.sha256,
                            "format_version": info.format_version,
                            "tensor_count": info.tensor_count,
                            "metadata_count": info.metadata_count,
                            "supported": True,
                            "valid": True,
                        }
                    )
                    existing = known.get(info.sha256)
                    if existing:
                        item["registered"] = True
                        item["duplicate"] = True
                        item["duplicate_of"] = {
                            "artifact_ref": existing.get("artifact_ref"),
                            "version_ref": existing.get("version_ref"),
                            "storage_ref": existing.get("storage_ref"),
                        }
                except ModelStorageError as exc:
                    item["error_code"] = exc.code
                    item["error_message"] = exc.message
                items.append(item)
            if truncated:
                break
        # 同一目录下不同路径但相同哈希的文件也标记 duplicate
        seen_hashes: dict[str, str] = {}
        for item in items:
            digest = item.get("sha256")
            if not digest:
                continue
            if digest in seen_hashes and not item.get("duplicate"):
                item["duplicate"] = True
                item["duplicate_of"] = {"storage_ref": seen_hashes[digest]}
            elif digest not in seen_hashes:
                seen_hashes[digest] = item["storage_ref"]
        from datetime import datetime, timezone

        return {
            "storage_available": True,
            "error_code": None,
            "detail": None,
            "items": items,
            "truncated": truncated,
            "skipped_symlinks": skipped_symlinks,
            "scanned_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        }