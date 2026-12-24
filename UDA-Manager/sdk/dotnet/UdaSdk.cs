using System;
using System.Collections.Generic;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;

namespace UDA.Sdk.Dotnet
{
    public class UdaException : Exception
    {
        public int? StatusCode { get; }
        public UdaException(string message, int? statusCode = null) : base(message)
        {
            StatusCode = statusCode;
        }
    }

    public class Device
    {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Platform { get; set; }
        public string Status { get; set; }
        public string LastSeen { get; set; }
        public string AgentVersion { get; set; }
    }

    public class RemoteSession
    {
        public int Id { get; set; }
        public string DeviceId { get; set; }
        public int? AdminId { get; set; }
        public string Status { get; set; }
        public string StartedAt { get; set; }
        public string EndedAt { get; set; }
    }

    public class AuditEvent
    {
        public int Id { get; set; }
        public string Actor { get; set; }
        public string Action { get; set; }
        public string Target { get; set; }
        public string Detail { get; set; }
        public string CreatedAt { get; set; }
    }

    public class App
    {
        public int Id { get; set; }
        public string AppId { get; set; }
        public string Name { get; set; }
        public string Status { get; set; }
    }

    public class UdaClient
    {
        private readonly HttpClient _http;
        private readonly string _baseUrl;
        private readonly string _token;
        private readonly TimeSpan _timeout;
        private static readonly JsonSerializerOptions _jsonOptions = new()
        {
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            PropertyNameCaseInsensitive = true
        };

        public UdaClient(string baseUrl, string token, TimeSpan? timeout = null)
        {
            _baseUrl = baseUrl.TrimEnd('/');
            _token = token;
            _timeout = timeout ?? TimeSpan.FromSeconds(15);
            _http = new HttpClient { Timeout = _timeout };
            _http.DefaultRequestHeaders.Add("Authorization", $"Bearer {token}");
            _http.DefaultRequestHeaders.Add("Accept", "application/json");
        }

        private async Task<T> RequestAsync<T>(HttpMethod method, string path, object body = null)
        {
            var url = $"{_baseUrl}{path}";
            var request = new HttpRequestMessage(method, url);
            if (body != null)
            {
                request.Content = new StringContent(JsonSerializer.Serialize(body, _jsonOptions), Encoding.UTF8, "application/json");
            }
            var response = await _http.SendAsync(request);
            var content = await response.Content.ReadAsStringAsync();
            if (!response.IsSuccessStatusCode)
            {
                throw new UdaException($"HTTP {(int)response.StatusCode}: {content}", (int)response.StatusCode);
            }
            if (string.IsNullOrWhiteSpace(content)) return default;
            return JsonSerializer.Deserialize<T>(content, _jsonOptions);
        }

        // ---------- 设备管理 ----------

        public Task<List<Device>> ListDevicesAsync() => RequestAsync<List<Device>>(HttpMethod.Get, "/api/v1/devices");

        public Task<Device> GetDeviceAsync(string deviceId) => RequestAsync<Device>(HttpMethod.Get, $"/api/v1/devices/{deviceId}");

        public Task<dynamic> RegisterDeviceAsync(string name, string platform, string osVersion,
            string agentVersion, string ownerType, string publicKey)
        {
            return RequestAsync<dynamic>(HttpMethod.Post, "/api/v1/devices/register", new
            {
                name,
                platform,
                os_version = osVersion,
                agent_version = agentVersion,
                owner_type = ownerType,
                public_key = publicKey
            });
        }

        public Task<dynamic> HeartbeatAsync(string deviceId, string deviceKey, string agentVersion = "1.0.0")
        {
            return RequestAsync<dynamic>(HttpMethod.Post, "/api/v1/devices/heartbeat", new
            {
                device_id = deviceId,
                device_key = deviceKey,
                agent_version = agentVersion
            });
        }

        // ---------- 授权管理 ----------

        public Task<dynamic> RequestGrantAsync(string deviceId, string appId, string permission)
        {
            return RequestAsync<dynamic>(HttpMethod.Post, "/api/v1/authorization/requests", new
            {
                device_id = deviceId,
                app_id = appId,
                permission
            });
        }

        public Task<bool> CheckGrantAsync(string deviceId, string permission)
        {
            return RequestAsync<dynamic>($"/api/v1/authorization/devices/{deviceId}/permissions/{permission}", HttpMethod.Get)
                .ContinueWith(t => t.Result?.granted ?? false);
        }

        public Task<dynamic> RevokeGrantAsync(string deviceId, string permission)
        {
            return RequestAsync<dynamic>(HttpMethod.Post, "/api/v1/authorization/revoke", new
            {
                device_id = deviceId,
                permission
            });
        }

        // ---------- 应用管理 ----------

        public Task<List<App>> ListAppsAsync() => RequestAsync<List<App>>(HttpMethod.Get, "/api/v1/apps");

        public Task<App> CreateAppAsync(string appId, string name)
        {
            return RequestAsync<App>(HttpMethod.Post, "/api/v1/apps", new { app_id = appId, name });
        }

        // ---------- 远程会话 ----------

        public Task<RemoteSession> CreateSessionAsync(string deviceId)
        {
            return RequestAsync<RemoteSession>(HttpMethod.Post, "/api/v1/sessions", new { device_id = deviceId });
        }

        public Task<dynamic> EndSessionAsync(object sessionId)
        {
            return RequestAsync<dynamic>(HttpMethod.Delete, $"/api/v1/sessions/{sessionId}");
        }

        // ---------- 文件传输 ----------

        public Task<List<dynamic>> ListFileTransfersAsync() => RequestAsync<List<dynamic>>(HttpMethod.Get, "/api/v1/files/transfers");

        // ---------- 审计 ----------

        public Task<List<AuditEvent>> ListAuditEventsAsync() => RequestAsync<List<AuditEvent>>(HttpMethod.Get, "/api/v1/audit/events");

        // ---------- 工具 ----------

        public async Task<bool> WaitForGrantAsync(string deviceId, string permission,
            int timeoutMs = 60000, int intervalMs = 2000)
        {
            var deadline = DateTime.UtcNow.AddMilliseconds(timeoutMs);
            while (DateTime.UtcNow < deadline)
            {
                if (await CheckGrantAsync(deviceId, permission)) return true;
                await Task.Delay(intervalMs);
            }
            return false;
        }
    }
}