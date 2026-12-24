import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    // antd 组件 + 多接口 mock 的页面测试在本机高负载时单条可达 8s+，5s 默认值会误判超时；
    // 放宽到 20s，断言强度不变（仍校验真实渲染结果与 API 调用）。
    testTimeout: 20000,
    hookTimeout: 20000,
  },
})
