import { App as AntdApp, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { BrowserRouter } from 'react-router-dom'
import { AuthProvider } from './contexts/AuthContext'
import { BackendProvider } from './contexts/BackendContext'
import AppRoutes from './router'

export default function App() {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: '#2563eb',
          colorInfo: '#2563eb',
          colorBgLayout: '#f2f4f8',
          borderRadius: 6,
          fontSize: 13,
        },
        components: {
          Layout: {
            siderBg: '#0b1324',
            headerBg: '#ffffff',
            bodyBg: '#f2f4f8',
          },
          Menu: {
            darkItemBg: '#0b1324',
            darkSubMenuItemBg: '#0b1324',
            darkItemSelectedBg: 'rgba(37, 99, 235, 0.28)',
            darkItemHoverBg: 'rgba(255, 255, 255, 0.08)',
            darkItemColor: 'rgba(255, 255, 255, 0.72)',
            darkItemSelectedColor: '#ffffff',
            darkGroupTitleColor: 'rgba(255, 255, 255, 0.38)',
            itemBorderRadius: 6,
          },
          Table: {
            headerBg: '#f8fafc',
            headerColor: '#475569',
            cellPaddingBlock: 10,
          },
          Card: {
            borderRadiusLG: 8,
          },
        },
      }}
    >
      <AntdApp>
        <AuthProvider>
          <BackendProvider>
            <BrowserRouter>
              <AppRoutes />
            </BrowserRouter>
          </BackendProvider>
        </AuthProvider>
      </AntdApp>
    </ConfigProvider>
  )
}
