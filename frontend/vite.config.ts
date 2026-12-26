import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const apiTarget = process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000'
const proxy = { '/api': apiTarget, '/ready': apiTarget, '/health': apiTarget }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy },
  // `vite preview` serves the production build with the same proxy (used by the e2e tests)
  preview: { proxy },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['./src/test-setup.ts'],
  },
})
