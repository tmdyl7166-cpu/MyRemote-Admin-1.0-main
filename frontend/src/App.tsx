import { useMemo } from 'react'
import { App as AntdApp, ConfigProvider, theme as antdTheme, type ThemeConfig } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { BrowserRouter } from 'react-router-dom'
import { AuthProvider } from './contexts/AuthContext'
import { BackendProvider } from './contexts/BackendContext'
import { ProjectProvider } from './contexts/ProjectContext'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import AppRoutes from './router'

function AppShell() {
  const { mode } = useTheme()
  const isDark = mode === 'dark'

  const themeConfig = useMemo<ThemeConfig>(
    () => ({
      algorithm: isDark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
      token: {
        colorPrimary: '#3b82f6',
        colorInfo: '#3b82f6',
        colorBgLayout: isDark ? '#0b1220' : '#f2f4f8',
        colorBgContainer: isDark ? '#111a2c' : '#ffffff',
        colorBgElevated: isDark ? '#16213a' : '#ffffff',
        colorBorder: isDark ? '#263248' : '#dbe2ea',
        colorBorderSecondary: isDark ? '#1e2a40' : '#e8edf3',
        colorText: isDark ? '#dbe4f0' : '#1f2937',
        colorTextSecondary: isDark ? '#94a3b8' : '#64748b',
        borderRadius: 6,
        fontSize: 13,
      },
      components: {
        Layout: {
          siderBg: '#0b1220',
          headerBg: isDark ? '#0f1728' : '#ffffff',
          bodyBg: isDark ? '#0b1220' : '#f2f4f8',
        },
        Menu: {
          darkItemBg: '#0b1220',
          darkSubMenuItemBg: '#0b1220',
          darkItemSelectedBg: 'rgba(59, 130, 246, 0.26)',
          darkItemHoverBg: 'rgba(255, 255, 255, 0.08)',
          darkItemColor: 'rgba(255, 255, 255, 0.72)',
          darkItemSelectedColor: '#ffffff',
          darkGroupTitleColor: 'rgba(255, 255, 255, 0.38)',
          itemBorderRadius: 6,
        },
        Table: {
          headerBg: isDark ? '#16213a' : '#f8fafc',
          headerColor: isDark ? '#cbd5e1' : '#475569',
          cellPaddingBlock: 10,
        },
        Card: {
          borderRadiusLG: 8,
        },
      },
    }),
    [isDark],
  )

  return (
    <ConfigProvider locale={zhCN} theme={themeConfig}>
      <AntdApp>
        <AuthProvider>
          <BackendProvider>
            <BrowserRouter>
              <ProjectProvider>
                <AppRoutes />
              </ProjectProvider>
            </BrowserRouter>
          </BackendProvider>
        </AuthProvider>
      </AntdApp>
    </ConfigProvider>
  )
}

export default function App() {
  return (
    <ThemeProvider>
      <AppShell />
    </ThemeProvider>
  )
}