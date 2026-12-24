using System.ServiceProcess;

namespace UDA.Agent.Service
{
    internal static class Program
    {
        static void Main()
        {
            using var service = new UdaAgentService();
            ServiceBase.Run(service);
        }
    }
}