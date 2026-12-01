import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  use: {
    baseURL: 'http://localhost:5174',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: '../api/.venv/bin/python ../../scripts/e2e_api.py',
      url: 'http://127.0.0.1:8001/healthz',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'PLAYWRIGHT=1 API_TARGET=http://127.0.0.1:8001 npm run dev -- --port 5174 --strictPort',
      url: 'http://localhost:5174',
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
