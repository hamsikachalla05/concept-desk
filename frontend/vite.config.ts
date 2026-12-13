import http from 'node:http'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // A keep-alive agent: with the default one, large responses (reports, PDFs) sometimes stalled half-way
    // through this proxy (measured: 3–29% of requests), leaving pages on a spinner. 0 of 160 with this agent.
    proxy: {
      '/api': {
        target: process.env.VITE_PROXY_TARGET ?? 'http://127.0.0.1:8000',
        changeOrigin: true,
        agent: new http.Agent({ keepAlive: true, maxSockets: 16 }),
      },
    },
  },
  test: { environment: 'jsdom', setupFiles: ['./src/test-setup.ts'], css: false },
})
