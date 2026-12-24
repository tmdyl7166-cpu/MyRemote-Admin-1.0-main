import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// AI Red Team 管理后台（独立前端）
// API 地址通过 VITE_API_BASE_URL 配置（默认 /api/v1，开发服务器代理到 http://localhost:8000）。
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    strictPort: false,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    host: true,
    port: 4173,
  },
  build: {
    // 拆分 vendor 与页面块，降低首屏单一构建块体积（Phase 1.3）
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('@ant-design/icons')) return 'vendor-icons'
          if (id.includes('/antd/') || id.includes('node_modules/antd')) return 'vendor-antd'
          if (/node_modules\/(rc-|@rc-component)/.test(id)) return 'vendor-rc'
          if (id.includes('react-router') || id.includes('react-dom') || id.includes('/react/')) return 'vendor-react'
          if (id.includes('dayjs')) return 'vendor-dayjs'
          return 'vendor-misc'
        },
      },
    },
  },
})
