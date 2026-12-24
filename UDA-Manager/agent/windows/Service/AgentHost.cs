using System;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace UDA.Agent.Service
{
    public class AgentHost
    {
        private readonly HttpClient _http = new();
        private string? _deviceId;
        private string? _deviceKey;
        private readonly string _serverUrl;

        public AgentHost(string? serverUrl = null)
        {
            _serverUrl = serverUrl ?? Environment.GetEnvironmentVariable("UDA_SERVER_URL") ?? "http://127.0.0.1:8080";
            _http.DefaultRequestHeaders.Add("Accept", "application/json");
        }

        public async Task StartAsync(CancellationToken ct)
        {
            // 1. 注册或恢复设备身份
            await RegisterOrRestoreAsync();

            // 2. 心跳 + 任务轮询循环
            while (!ct.IsCancellationRequested)
            {
                try
                {
                    await SendHeartbeatAsync(ct);
                    await PollTasksAsync(ct);
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"[UDA Agent] 通信异常: {ex.Message}");
                }
                await Task.Delay(TimeSpan.FromSeconds(15), ct);
            }
        }

        public Task StopAsync() => Task.CompletedTask;

        private async Task RegisterOrRestoreAsync()
        {
            // TODO: 从本地持久化读取 device_id/device_key；若不存在则调用注册接口
            Console.WriteLine($"[UDA Agent] 连接服务端 {_serverUrl}");
        }

        private async Task SendHeartbeatAsync(CancellationToken ct)
        {
            var payload = new { device_id = _deviceId, device_key = _deviceKey, agent_version = "1.0.0" };
            var json = JsonSerializer.Serialize(payload);
            var content = new StringContent(json, Encoding.UTF8, "application/json");
            // TODO: 实际调用 /api/v1/devices/heartbeat
            Console.WriteLine("[UDA Agent] 心跳发送");
        }

        private async Task PollTasksAsync(CancellationToken ct)
        {
            // TODO: 调用 /api/v1/devices/{device_id}/tasks 并执行
            Console.WriteLine("[UDA Agent] 轮询任务");
        }
    }
}