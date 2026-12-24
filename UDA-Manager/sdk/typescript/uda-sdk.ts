/**
 * UDA Manager TypeScript SDK
 * 第三方 TypeScript/JavaScript 程序通过本 SDK 接入本地 UDA Agent 及服务端 API
 */

export class UDAError extends Error {
  constructor(public message: string, public status?: number) {
    super(message);
    this.name = "UDAError";
  }
}

export interface Device {
  id: string;
  name: string;
  platform: string;
  status: string;
  last_seen?: string;
  agent_version?: string;
}

export interface PermissionGrant {
  device_id: string;
  permission: string;
  granted: boolean;
  source: string;
  decided_at: string;
}

export interface RemoteSession {
  id: number;
  device_id: string;
  admin_id?: number;
  status: string;
  started_at: string;
  ended_at?: string;
}

export interface AuditEvent {
  id: number;
  actor: string;
  action: string;
  target: string;
  detail: string;
  created_at: string;
}

export interface App {
  id: number;
  app_id: string;
  name: string;
  status: string;
}

export class UDAClient {
  private base: string;
  private token: string;
  private timeout: number;

  constructor(baseUrl: string, token: string, timeout = 15000) {
    this.base = baseUrl.replace(/\/+$/, "");
    this.token = token;
    this.timeout = timeout;
  }

  private async request<T>(
    method: string,
    path: string,
    body?: unknown
  ): Promise<T> {
    const url = `${this.base}${path}`;
    const headers: HeadersInit = {
      Authorization: `Bearer ${this.token}`,
      "Content-Type": "application/json",
    };

    const init: RequestInit = {
      method,
      headers,
    };

    if (body !== undefined) {
      init.body = JSON.stringify(body);
    }

    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), this.timeout);

      const response = await fetch(url, { ...init, signal: controller.signal });
      clearTimeout(timeoutId);

      if (!response.ok) {
        const detail = await response.text().catch(() => "");
        throw new UDAError(`HTTP ${response.status}: ${detail}`, response.status);
      }

      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        return (await response.json()) as T;
      }
      return undefined as unknown as T;
    } catch (err) {
      if (err instanceof UDAError) throw err;
      throw new UDAError(`Network error: ${(err as Error).message}`);
    }
  }

  // ---------- 设备管理 ----------

  async listDevices(): Promise<Device[]> {
    return this.request<Device[]>("/api/v1/devices");
  }

  async getDevice(deviceId: string): Promise<Device> {
    return this.request<Device>(`/api/v1/devices/${deviceId}`);
  }

  async registerDevice(params: {
    name: string;
    platform: string;
    os_version: string;
    agent_version: string;
    owner_type: "personal" | "company";
    public_key: string;
  }): Promise<{ device_id: string; device_key: string; status: string }> {
    return this.request("/api/v1/devices/register", "POST", params);
  }

  async heartbeat(params: {
    device_id: string;
    device_key: string;
    agent_version?: string;
  }): Promise<{ ok: boolean }> {
    return this.request("/api/v1/devices/heartbeat", "POST", params);
  }

  // ---------- 授权管理 ----------

  async requestGrant(params: {
    device_id: string;
    app_id: string;
    permission: string;
  }): Promise<{ id: number; status: string }> {
    return this.request("/api/v1/authorization/requests", "POST", params);
  }

  async checkGrant(deviceId: string, permission: string): Promise<{ granted: boolean }> {
    return this.request(
      `/api/v1/authorization/devices/${deviceId}/permissions/${permission}`
    );
  }

  async revokeGrant(params: {
    device_id: string;
    permission: string;
  }): Promise<{ ok: boolean }> {
    return this.request("/api/v1/authorization/revoke", "POST", params);
  }

  // ---------- 应用管理 ----------

  async listApps(): Promise<App[]> {
    return this.request<App[]>("/api/v1/apps");
  }

  async createApp(appId: string, name: string): Promise<App> {
    return this.request<App>("/api/v1/apps", "POST", { app_id: appId, name });
  }

  // ---------- 远程会话 ----------

  async createSession(deviceId: string): Promise<RemoteSession> {
    return this.request<RemoteSession>("/api/v1/sessions", "POST", {
      device_id: deviceId,
    });
  }

  async endSession(sessionId: string | number): Promise<{ ok: boolean }> {
    return this.request(`/api/v1/sessions/${sessionId}`, "DELETE");
  }

  // ---------- 文件传输 ----------

  async listFileTransfers(): Promise<Array<Record<string, unknown>>> {
    return this.request<Array<Record<string, unknown>>>("/api/v1/files/transfers");
  }

  // ---------- 审计 ----------

  async listAuditEvents(): Promise<AuditEvent[]> {
    return this.request<AuditEvent[]>("/api/v1/audit/events");
  }

  // ---------- 工具 ----------

  async waitForGrant(
    deviceId: string,
    permission: string,
    timeoutMs = 60000,
    intervalMs = 2000
  ): Promise<boolean> {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const result = await this.checkGrant(deviceId, permission);
      if (result.granted) return true;
      await new Promise((r) => setTimeout(r, intervalMs));
    }
    return false;
  }
}