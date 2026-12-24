using System;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;

namespace UDA.Agent.Desktop
{
    public partial class App : Application
    {
        protected override void OnStartup(StartupEventArgs e)
        {
            base.OnStartup(e);
            var main = new MainWindow();
            main.Show();
        }

        [STAThread]
        public static void Main()
        {
            using var mutex = new Mutex(true, "UDA.Agent.Desktop", out bool createdNew);
            if (!createdNew)
            {
                MessageBox.Show("UDA Agent 界面已经在运行。", "UDA Agent");
                return;
            }
            var app = new App();
            app.InitializeComponent();
            app.Run();
        }
    }
}