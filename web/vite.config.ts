import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig(({ mode }) => {
  const backend = mode === 'e2e' ? 'http://127.0.0.1:8012' : 'http://127.0.0.1:8011'
  // Preserve the browser-facing Host so Django can validate the same-origin CSRF token.
  const proxy = { target: backend, changeOrigin: false }
  return {
    plugins: [react()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: {
      host: 'localhost',
      port: 5173,
      strictPort: true,
      proxy: { '/api': proxy, '/admin': proxy, '/static': proxy },
    },
  }
})
