import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 夜灵 AI 全球攻防 管理后台（独立前端）
//
// 同一份配置服务三种启动方式：
// 1. 本机开发：监听 0.0.0.0:5173，浏览器用 http://localhost:5173，`/api` 代理到 127.0.0.1:8000；
// 2. 云端容器（GitHub Codespaces / Gitpod / 云主机）：外部访问域名类似
//    `<工作区>-5173.app.github.dev`，Vite 默认会以 "Blocked request" 拦掉陌生 Host，
//    这里放开 Host 校验并把 HMR 改成 wss:443；端口固定（strictPort）以免自动换端口让转发失效；
// 3. 单端口反向代理：用 BACKEND_URL 指向真实后端，前端只暴露一个入口。
//
// 可覆盖的环境变量：
//   PORT / VITE_DEV_PORT  前端端口（默认 5173）
//   BACKEND_URL           代理目标（默认 http://127.0.0.1:8000）
//   VITE_PUBLIC_ENTRY     置 1 时按云端方式处理（即使没有 CODESPACES 变量）
const env = process.env
const isCloudRuntime = Boolean(
  env.CODESPACES ||
    env.CODESPACE_NAME ||
    env.GITPOD_WORKSPACE_ID ||
    env.REMOTE_CONTAINERS ||
    env.VITE_PUBLIC_ENTRY,
)
const devPort = Number(env.VITE_DEV_PORT || env.PORT || 5173)
const backendUrl = env.BACKEND_URL || env.VITE_PROXY_TARGET || 'http://127.0.0.1:8000'

// 启动自检：打印实际生效参数，避免"以为开了公网其实没有"
console.log(`[vite] 入口 host=0.0.0.0 port=${devPort} 云端=${isCloudRuntime} 代理 /api → ${backendUrl}`)

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: devPort,
    // 端口被占用时直接失败，而不是悄悄换成 5174（云端转发的是固定端口）
    strictPort: true,
    // 云端预览域名每次不同，放开 Host 校验；访问控制由后端登录态负责
    allowedHosts: true,
    hmr: isCloudRuntime ? { protocol: 'wss', clientPort: 443 } : undefined,
    proxy: {
      '/api': {
        target: backendUrl,
        changeOrigin: true,
        secure: false,
      },
    },
  },
  preview: {
    host: '0.0.0.0',
    port: devPort,
    strictPort: true,
    allowedHosts: true,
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
