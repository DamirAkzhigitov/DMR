import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig(({ mode }) => {
  const backend = mode === 'e2e' ? 'http://127.0.0.1:8012' : 'http://127.0.0.1:8011'
  return {
    plugins: [react()],
    server: {
      host: 'localhost',
      port: 5173,
      strictPort: true,
      proxy: { '/api': backend, '/admin': backend, '/static': backend },
    },
  }
})
