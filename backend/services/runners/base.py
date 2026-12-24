"""AI Red Team - 受限执行器基础模块

负责 Runner 基础类、数据结构、HTTP 请求预算和执行生命周期。
注册表（Runner 注册、导入和获取）应由 __init__.py 管理，base.py 仅提供基础设施。

约束：
- 所有 Runner 只能通过 HttpBudget 发起受限 HTTP 请求；
- 请求次数、单请求超时、响应大小均受预算限制；
- 禁止自动重定向与环境代理（follow_redirects=False, trust_env=False）；
- 目标主机解析结果与固定 IP 比对，实际连接对端地址必须与验证通过的地址一致；
- HTTPS 通过 sni_hostname 保留原始主机名与证书验证，不破坏 TLS 校验；
- 执行顺序统一为 guard -> execute -> cleanup，异常与拦截路径同样执行清理。
"""

from __future__ import annotations

import ipaddress
import ssl
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union
from urllib.parse import urlparse, urlunparse

import httpx

from backend.core.config import settings
from backend.services.environment_service import (
    ALLOWED_ISOLATION_LEVELS,
    check_target_in_scope,
    check_target_pinning,
    resolve_host_ips,
)


@dataclass
class RunnerMetadata:
    """Runner 元数据描述"""
    runner_key: str
    name: str
    version: str
    purpose: str
    category: str = ""
    default_max_requests: int = 5
    default_max_file_bytes: int = settings.EXECUTION_MAX_FILE_BYTES
    # 所有 Runner 统一走 guard()：环境须已授权 + isolated/strict + 目标已登记且 DNS 固定。
    # 这里显式声明，避免 /tools/runners 靠猜测或缺失字段拼契约。
    authorization_requirement: str = "环境须 authorized + isolated/strict，目标须已登记并通过 DNS 固定校验"


class RunnerBlocked(Exception):
    """当守卫检查失败或请求超出安全边界时抛出"""
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class RunnerLimitExceeded(RunnerBlocked):
    """当执行超出配置的预算限制时抛出"""
    def __init__(self, limit: str, current: int = 0, maximum: int = 0):
        self.limit = limit
        self.current = current
        self.maximum = maximum
        if maximum:
            super().__init__(f"{limit}（当前 {current}/{maximum}）")
        else:
            super().__init__(limit)


class HttpBudget:
    """HTTP 请求预算上下文管理器

    - 每次请求前检查次数预算；
    - 解析目标主机并与固定地址比对，DNS 漂移时拒绝；
    - 通过改写 URL 主机为已解析 IP 建立连接，同时保留原始 Host 头；
    - HTTPS 通过请求扩展 sni_hostname 保留原始主机名与证书验证；
    - 连接建立后校验实际对端 IP 属于验证通过的地址集合；
    - 流式读取响应体并在超过 max_response_bytes 时立即中止；
    - 退出上下文时关闭底层 HTTP 客户端。
    """

    def __init__(
        self,
        *,
        max_requests: int,
        timeout_seconds: float,
        expected_ips: Optional[List[str]] = None,
        verify: Union[bool, ssl.SSLContext] = True,
        max_response_bytes: Optional[int] = None,
        max_file_bytes: Optional[int] = None,
    ) -> None:
        self.max_requests = max(1, int(max_requests or 1))
        self.timeout_seconds = max(0.1, float(timeout_seconds or 1))
        self.expected_ips: Optional[List[str]] = (
            sorted({str(ip) for ip in expected_ips}) if expected_ips is not None else None
        )
        self.max_response_bytes = self.resolve_response_limit(max_response_bytes)
        self.max_file_bytes = self.resolve_file_limit(max_file_bytes)
        self.requests_sent = 0
        self.last_peer_ip: Optional[str] = None
        self._verify = verify
        self._bearer_token: Optional[str] = None
        self._client: Optional[httpx.Client] = None
        self._host_pins: Dict[str, List[str]] = {}

    # --- 统一预算配置（系统硬上限由 backend/core/config.py 管理） ---

    @staticmethod
    def system_response_cap() -> int:
        return max(1, int(settings.EXECUTION_MAX_RESPONSE_BYTES))

    @staticmethod
    def system_file_cap() -> int:
        return max(1, int(settings.EXECUTION_MAX_FILE_BYTES))

    @classmethod
    def resolve_response_limit(cls, value: Optional[int]) -> int:
        cap = cls.system_response_cap()
        if value is None:
            return cap
        try:
            requested = int(value)
        except (TypeError, ValueError) as exc:
            raise RunnerBlocked(f"响应大小限制非法: {value!r}") from exc
        return max(1, min(requested, cap))

    @classmethod
    def resolve_file_limit(cls, value: Optional[int]) -> int:
        cap = cls.system_file_cap()
        if value is None:
            return cap
        try:
            requested = int(value)
        except (TypeError, ValueError) as exc:
            raise RunnerBlocked(f"文件大小限制非法: {value!r}") from exc
        return max(1, min(requested, cap))

    def _effective_response_limit(self, max_response_bytes: Optional[int]) -> int:
        requested = self.resolve_response_limit(max_response_bytes)
        return max(1, min(requested, self.max_response_bytes))

    # --- 生命周期 ---

    def __enter__(self) -> "HttpBudget":
        self._get_client()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.close()
        return False

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                verify=self._verify,
            )
        return self._client

    # --- 预算与认证 ---

    def remaining(self) -> int:
        return max(0, self.max_requests - self.requests_sent)

    def _consume(self) -> None:
        if self.remaining() <= 0:
            raise RunnerLimitExceeded(
                f"超出单次执行请求次数限制 max_requests={self.max_requests}",
                self.requests_sent,
                self.max_requests,
            )
        self.requests_sent += 1

    def set_bearer_token(self, token: Optional[str]) -> None:
        token = (token or "").strip()
        self._bearer_token = token or None

    # --- DNS / IP 固定与连接校验 ---

    def _resolve_and_pin(self, host: str) -> List[str]:
        if host in self._host_pins:
            return self._host_pins[host]
        ips = resolve_host_ips(host)
        if not ips:
            raise RunnerBlocked(f"无法解析目标主机: {host}")
        normalized = sorted({str(ip).strip() for ip in ips})
        for ip in normalized:
            try:
                ipaddress.ip_address(ip)
            except ValueError as exc:
                raise RunnerBlocked(f"目标解析结果非法: {ip}") from exc
        if self.expected_ips is not None:
            if not self.expected_ips:
                raise RunnerBlocked("目标未固定解析地址（expected_ips 为空），拒绝请求")
            if normalized != self.expected_ips:
                raise RunnerBlocked(
                    f"目标解析地址发生变化：固定 {self.expected_ips}，当前 {normalized}"
                )
        self._host_pins[host] = normalized
        return normalized

    def _prepare_target(self, url: str):
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            raise RunnerBlocked(f"不支持的请求协议: {scheme or '空'}")
        host = parsed.hostname
        if not host:
            raise RunnerBlocked("请求 URL 缺少主机名")
        ips = self._resolve_and_pin(host)
        ip = ips[0]
        port = parsed.port
        default_port = 443 if scheme == "https" else 80
        ip_netloc = f"[{ip}]" if ":" in ip else ip
        if port is not None:
            ip_netloc = f"{ip_netloc}:{port}"
        pinned_url = urlunparse(parsed._replace(netloc=ip_netloc))
        host_for_header = f"[{host}]" if ":" in host else host
        if port is not None and port != default_port:
            host_for_header = f"{host_for_header}:{port}"
        extensions = {"sni_hostname": host} if scheme == "https" else {}
        return pinned_url, host_for_header, extensions, set(ips)

    def _check_peer_ip(self, peer_ip: str, allowed_ips: set) -> None:
        if peer_ip not in allowed_ips:
            raise RunnerBlocked(
                f"实际连接地址 {peer_ip} 与验证通过的地址 {sorted(allowed_ips)} 不一致"
            )

    def _verify_connected_peer(self, response: httpx.Response, allowed_ips: set) -> None:
        stream = response.extensions.get("network_stream")
        server_addr = stream.get_extra_info("server_addr") if stream is not None else None
        if not server_addr:
            raise RunnerBlocked("无法获取实际连接对端地址，拒绝未验证的连接")
        peer_ip = str(server_addr[0])
        self._check_peer_ip(peer_ip, allowed_ips)
        self.last_peer_ip = peer_ip

    # --- 上传文件大小预检（在发起任何 HTTP 请求之前执行） ---

    def _coerce_file_content(self, field_name: str, content: Any, remaining: int) -> bytes:
        if isinstance(content, (bytes, bytearray, memoryview)):
            raw = bytes(content)
        elif isinstance(content, str):
            raw = content.encode("utf-8")
        else:
            read = getattr(content, "read", None)
            if not callable(read):
                raise RunnerBlocked(
                    f"不支持的文件内容类型（字段 {field_name}）: {type(content).__name__}"
                )
            # 未知大小的流采用有界读取：最多读取剩余允许字节 + 1，超过即拒绝
            raw = read(max(0, remaining) + 1)
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            elif isinstance(raw, (bytearray, memoryview)):
                raw = bytes(raw)
            if not isinstance(raw, bytes):
                raise RunnerBlocked(f"不支持的文件流读取结果类型（字段 {field_name}）")
        if len(raw) > remaining:
            raise RunnerLimitExceeded(
                f"上传文件大小超过限制 max_file_bytes={self.max_file_bytes}",
                len(raw),
                self.max_file_bytes,
            )
        return raw

    def _normalize_files(self, files: Any) -> List[tuple]:
        if isinstance(files, dict):
            pairs = list(files.items())
        elif isinstance(files, (list, tuple)):
            pairs = list(files)
        else:
            raise RunnerBlocked(f"不支持的上传文件参数类型: {type(files).__name__}")
        normalized: List[tuple] = []
        total = 0
        for item in pairs:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise RunnerBlocked(
                    "上传文件参数格式非法，应为 (字段名, 文件内容) 或 (字段名, 文件元组)"
                )
            field_name, value = item
            if isinstance(value, tuple):
                if len(value) < 2 or len(value) > 4:
                    raise RunnerBlocked(f"上传文件元组格式非法（字段 {field_name}）")
                filename = value[0]
                content = value[1]
                extra = tuple(value[2:])
            else:
                filename = field_name
                content = value
                extra = ()
            raw = self._coerce_file_content(field_name, content, self.max_file_bytes - total)
            total += len(raw)
            if total > self.max_file_bytes:
                raise RunnerLimitExceeded(
                    f"上传文件总大小超过限制 max_file_bytes={self.max_file_bytes}",
                    total,
                    self.max_file_bytes,
                )
            normalized.append((field_name, (filename, raw, *extra)))
        return normalized

    # --- 请求发送 ---

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Any = None,
        files: Optional[Any] = None,
        data: Optional[Dict[str, Any]] = None,
        max_response_bytes: Optional[int] = None,
    ) -> httpx.Response:
        response_limit = self._effective_response_limit(max_response_bytes)
        pinned_url, host_header, extensions, allowed_ips = self._prepare_target(url)
        self._consume()
        headers: Dict[str, str] = {"Host": host_header}
        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"
        client = self._get_client()
        try:
            with client.stream(
                method,
                pinned_url,
                params=params,
                json=json_body,
                files=files,
                data=data,
                headers=headers,
                extensions=extensions or None,
            ) as stream_resp:
                self._verify_connected_peer(stream_resp, allowed_ips)
                declared_length = stream_resp.headers.get("content-length")
                if declared_length is not None:
                    try:
                        declared_value = int(declared_length)
                    except ValueError:
                        declared_value = None
                    if declared_value is not None and declared_value > response_limit:
                        raise RunnerLimitExceeded(
                            f"响应大小超过限制 max_response_bytes={response_limit}",
                            declared_value,
                            response_limit,
                        )
                chunks: List[bytes] = []
                total = 0
                for chunk in stream_resp.iter_bytes(chunk_size=8192):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > response_limit:
                        raise RunnerLimitExceeded(
                            f"响应大小超过限制 max_response_bytes={response_limit}",
                            total,
                            response_limit,
                        )
                    chunks.append(chunk)
                content = b"".join(chunks)
                return httpx.Response(
                    status_code=stream_resp.status_code,
                    headers=stream_resp.headers,
                    content=content,
                    request=stream_resp.request,
                    extensions=stream_resp.extensions,
                )
        except (RunnerLimitExceeded, httpx.TimeoutException):
            # 超限 / 超时后立即关闭客户端，确保底层连接被释放
            self.close()
            raise

    def get(
        self,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        max_response_bytes: Optional[int] = None,
    ) -> httpx.Response:
        return self._request(
            "GET",
            url,
            params=params,
            max_response_bytes=max_response_bytes,
        )

    def post_json(
        self,
        url: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        json_data: Optional[Dict[str, Any]] = None,
        max_response_bytes: Optional[int] = None,
    ) -> httpx.Response:
        body = payload if payload is not None else json_data
        return self._request(
            "POST",
            url,
            json_body=body if body is not None else {},
            max_response_bytes=max_response_bytes,
        )

    def post_files(
        self,
        url: str,
        files: Optional[Any] = None,
        data: Optional[Dict[str, Any]] = None,
        *,
        max_response_bytes: Optional[int] = None,
    ) -> httpx.Response:
        normalized = self._normalize_files(files) if files else []
        return self._request(
            "POST",
            url,
            files=normalized or None,
            data=data or {},
            max_response_bytes=max_response_bytes,
        )

    @property
    def requests_used(self) -> int:
        return self.requests_sent


@dataclass
class RunnerContext:
    """执行上下文"""
    task: object
    environment: object
    target: object
    scenario: object
    tool: object
    operator_id: str
    timeout_seconds: int
    max_requests: int
    max_file_bytes: int
    max_response_bytes: Optional[int] = None


@dataclass
class RunnerResult:
    """Runner 执行结果"""
    status: str
    summary: str
    output: Optional[Dict] = None
    evidence: Optional[List] = None
    error: Optional[str] = None
    cleanup: Optional[Dict[str, Any]] = None


@dataclass
class RunnerEvidence:
    """单个证据条目"""
    data_type: str
    content: any
    source: str = ""
    marker_id: Optional[str] = None
    access_status: str = "none"
    transfer_status: str = "none"
    received_at: Optional[object] = None


class BaseRunner(ABC):
    """所有具体 Runner 的基类"""
    metadata: RunnerMetadata = RunnerMetadata(
        runner_key="base_runner",
        name="Base Runner",
        version="0.1.0",
        purpose="基础执行器基类",
    )
    last_cleanup: Optional[Dict[str, Any]] = None

    def run(self, ctx: RunnerContext) -> RunnerResult:
        """统一执行顺序 guard -> execute -> cleanup。

        - guard / execute 抛出异常时仍执行 cleanup，随后重新抛出原始异常；
        - cleanup 自身异常不会覆盖原始执行异常；
        - 正常返回时结果统一补齐 output / evidence / cleanup 字段。
        """
        try:
            self.guard(ctx)
            result = self.execute(ctx)
        except BaseException:
            self.last_cleanup = self._run_cleanup(ctx)
            raise

        if result is None:
            result = RunnerResult(
                status="failed",
                summary="执行器未返回结果",
                error="Runner returned no result",
            )
        if result.output is None:
            result.output = {}
        if result.evidence is None:
            result.evidence = []
        cleanup = self._run_cleanup(ctx)
        self.last_cleanup = cleanup
        result.cleanup = cleanup
        return result

    def _run_cleanup(self, ctx: RunnerContext) -> Dict[str, Any]:
        try:
            info = self.cleanup(ctx)
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "failed",
                "error": f"{exc.__class__.__name__}: {exc}",
                "actions": [],
            }
        if not isinstance(info, dict):
            info = {"status": "completed", "actions": []}
        info.setdefault("status", "completed")
        return info

    def guard(self, ctx: RunnerContext) -> None:
        env = ctx.environment
        if (env.isolation_level or "") not in ALLOWED_ISOLATION_LEVELS:
            raise RunnerBlocked("环境隔离级别不满足执行要求（需 strict / isolated）")
        if not env.isolation_verified:
            raise RunnerBlocked("环境尚未通过隔离与连通性检查")
        evidence = env.isolation_evidence if isinstance(env.isolation_evidence, dict) else None
        if not evidence or evidence.get("passed") is not True:
            raise RunnerBlocked("环境缺少有效的隔离验证证据")
        if not ctx.target.enabled:
            raise RunnerBlocked("测试目标已停用")
        in_scope, detail, _ = check_target_in_scope(ctx.target, env.network_cidr)
        if not in_scope:
            raise RunnerBlocked(f"目标不在授权网络范围: {detail}")
        pinned_ok, pinned_detail, _ = check_target_pinning(ctx.target, env.network_cidr)
        if not pinned_ok:
            raise RunnerBlocked(f"目标解析地址复核失败: {pinned_detail}")

    @abstractmethod
    def execute(self, ctx: RunnerContext) -> RunnerResult:
        raise NotImplementedError("Subclasses must implement execute method")

    def cleanup(self, ctx: RunnerContext) -> Dict[str, Any]:
        return {
            "status": "completed",
            "actions": ["HTTP 客户端已关闭", "未生成本地临时文件残留"],
        }
