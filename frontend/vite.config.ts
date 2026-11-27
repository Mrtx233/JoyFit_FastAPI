import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

const frontendRoot = fileURLToPath(new URL('.', import.meta.url))

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, frontendRoot, ''), ...process.env }
  const port = Number(env.JOYFIT_FRONTEND_PORT || 5173)
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('JOYFIT_FRONTEND_PORT 必须是 1—65535 的整数')
  }
  const target = env.JOYFIT_BACKEND_PROXY_TARGET || 'http://127.0.0.1:8000'
  const proxyUrl = new URL(target)
  if (!['http:', 'https:'].includes(proxyUrl.protocol) || proxyUrl.username || proxyUrl.password) {
    throw new Error('开发代理必须使用不含凭据的 HTTP/HTTPS 地址')
  }
  const proxy = { target, changeOrigin: false }

  return {
    root: frontendRoot,
    envDir: frontendRoot,
    plugins: [vue()],
    server: {
      host: env.JOYFIT_FRONTEND_HOST || '127.0.0.1',
      port,
      strictPort: true,
      proxy: { '/api': proxy, '/avatar': proxy, '/uploads/avatar': proxy },
    },
    preview: { host: '127.0.0.1', port, strictPort: true },
    test: {
      environment: 'jsdom',
      include: ['src/**/*.spec.ts'],
      clearMocks: true,
      restoreMocks: true,
    },
  }
})
