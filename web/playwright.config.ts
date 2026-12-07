import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  workers: 1, // The replay and trading tests share one simulated exchange clock.
  use: {
    baseURL: 'http://localhost:5174',
    launchOptions: { executablePath: process.env.DMR_CHROMIUM_PATH },
  },
  webServer: [
    {
      command: 'exec .venv/bin/python backend/tests/replay_server.py',
      cwd: '..',
      url: 'http://127.0.0.1:8012/api/v1/market/status/',
      gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
    },
    {
      command: 'npm run dev -- --port 5174 --mode e2e',
      url: 'http://localhost:5174',
    },
  ],
})
