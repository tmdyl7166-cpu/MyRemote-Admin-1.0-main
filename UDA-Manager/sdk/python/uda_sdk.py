"""UDA Manager Python SDK

第三方 Python 程序通过本 SDK 接入本地 UDA Agent 及服务端 API。
所有请求均携带 Bearer Token，Agent 验证应用身份后返回授权结果。
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional
import urllib.request
import urllib.error


class UDAError(Exception):
    """SDK 基础异常。"""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


class UDAClient:
    """UDA Manager 客户端。

    Args:
        base_url: 服务端基础地址，例如 http://127.0.0.1:8080
        token: 管理员 Bearer Token
        timeout: 请求超时秒数
    """

    def __init__(self, base_url: str, token: str, timeout: float = 15.0):
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(self, method: str, path: str, body: Optional[dict] = None) -> Any:
        url = f"{self.base}{path}"
        data = None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise UDAError(f"HTTP {e.code}: {detail}", status=e.code)
        except urllib.error.URLError as e:
            raise UDAError(f"网络错误: {e.reason}")

    # ---------- 设备管理 ----------

    def devices(self) -> List[dict]:
        """获取所有设备列表。"""
        return self._request("GET", "/api/v1/devices") or []

    def get_device(self, device_id: str) -> dict:
        """获取单台设备详情。"""
        return self._request("GET", f"/api/v1/devices/{device_id}")

    def register_device(
        self,
        name: str,
        platform: str,
        os_version: str,
        agent_version: str,
        owner_type: str,
        public_key: str,
    ) -> dict:
        """注册一台设备。"""
        return self._request(
            "POST",
            "/api/v1/devices/register",
            body={
                "name": name,
                "platform": platform,
                "os_version": os_version,
                "agent_version": agent_version,
                "owner_type": owner_type,
                "public_key": public_key,
            },
        )

    def heartbeat(self, device_id: str, device_key: str, agent_version: str = "1.0.0") -> dict:
        """发送设备心跳。"""
        return self._request(
            "POST",
            "/api/v1/devices/heartbeat",
            body={
                "device_id": device_id,
                "device_key": device_key,
                "agent_version": agent_version,
            },
        )

    # ---------- 授权管理 ----------

    def request_grant(self, device_id: str, app_id: str, permission: str) -> dict:
        """申请设备授权（进入等待用户确认状态）。"""
        return self._request(
            "POST",
            "/api/v1/authorization/requests",
            body={
                "device_id": device_id,
                "app_id": app_id,
                "permission": permission,
            },
        )

    def check_grant(self, device_id: str, permission: str) -> bool:
        """检查设备对指定权限的授权状态。"""
        resp = self._request(
            "GET",
            f"/api/v1/authorization/devices/{device_id}/permissions/{permission}",
        )
        return bool(resp and resp.get("granted"))

    def revoke_grant(self, device_id: str, permission: str) -> dict:
        """撤销设备对指定权限的授权。"""
        return self._request(
            "POST",
            "/api/v1/authorization/revoke",
            body={"device_id": device_id, "permission": permission},
        )

    # ---------- 应用管理 ----------

    def list_apps(self) -> List[dict]:
        """获取接入应用列表。"""
        return self._request("GET", "/api/v1/apps") or []

    def create_app(self, app_id: str, name: str) -> dict:
        """创建接入应用。"""
        return self._request(
            "POST",
            "/api/v1/apps",
            body={"app_id": app_id, "name": name},
        )

    # ---------- 远程会话 ----------

    def create_session(self, device_id: str) -> dict:
        """发起远程会话。"""
        return self._request(
            "POST",
            "/api/v1/sessions",
            body={"device_id": device_id},
        )

    def end_session(self, session_id: str | int) -> dict:
        """结束远程会话。"""
        return self._request("DELETE", f"/api/v1/sessions/{session_id}")

    # ---------- 文件传输 ----------

    def list_file_transfers(self) -> List[dict]:
        """获取文件传输记录。"""
        return self._request("GET", "/api/v1/files/transfers") or []

    # ---------- 审计 ----------

    def list_audit_events(self) -> List[dict]:
        """获取审计事件列表。"""
        return self._request("GET", "/api/v1/audit/events") or []

    # ---------- 工具 ----------

    def wait_for_grant(
        self,
        device_id: str,
        permission: str,
        timeout: float = 60.0,
        interval: float = 2.0,
    ) -> bool:
        """轮询等待授权结果，直到超时。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.check_grant(device_id, permission):
                return True
            time.sleep(interval)
        return False
