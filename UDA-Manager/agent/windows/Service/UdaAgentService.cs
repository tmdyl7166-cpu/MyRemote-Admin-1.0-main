using System;
using System.ServiceProcess;
using System.Threading;
using System.Threading.Tasks;

namespace UDA.Agent.Service
{
    public partial class UdaAgentService : ServiceBase
    {
        private readonly CancellationTokenSource _cts = new();
        private AgentHost? _host;

        public UdaAgentService()
        {
            ServiceName = "UDA.Agent.Service";
            CanStop = true;
            CanShutdown = true;
            AutoLog = true;
        }

        protected override void OnStart(string[] args)
        {
            _host = new AgentHost();
            _ = _host.StartAsync(_cts.Token);
        }

        protected override void OnStop()
        {
            _cts.Cancel();
            _host?.StopAsync().Wait(TimeSpan.FromSeconds(5));
        }

        protected override void OnShutdown()
        {
            OnStop();
        }
    }
}