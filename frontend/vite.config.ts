import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { apiOrigin, securityHeaders } from './src/securityHeaders.ts'

const apiTarget = process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000'
const proxy = { '/api': apiTarget, '/ready': apiTarget, '/health': apiTarget }

export default defineConfig(({ command, mode }) => {
  const apiBase = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_BASE_URL
  const crossOrigin = apiOrigin(apiBase)
  if (command === 'build' && crossOrigin) {
    console.warn(
      `VITE_API_BASE_URL is on another origin (${crossOrigin}): add it to connect-src in ` +
        'nginx-security-headers.conf, or the browser will block every API request.',
    )
  }
  return {
    plugins: [react(), tailwindcss()],
    server: { port: 5173, proxy },
    // `vite preview` serves the production build with the same proxy and the deployment's
    // security headers (used by the e2e tests)
    preview: { proxy, headers: securityHeaders(apiBase) },
    test: {
      environment: 'jsdom',
      include: ['src/**/*.test.{ts,tsx}'],
      setupFiles: ['./src/test-setup.ts'],
    },
  }
})
