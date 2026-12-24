using System.Windows;

namespace UDA.Agent.Desktop
{
    public partial class MainWindow : Window
    {
        public MainWindow()
        {
            InitializeComponent();
            Title = "UDA Agent - 统一设备授权与远程管理";
            Width = 800;
            Height = 600;
        }
    }
}