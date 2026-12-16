import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  reporter: [['list'], ['json', 'e2e-results.json']],
  use: {
    baseURL: 'http://localhost:4173',
    headless: true,
    viewport: { width: 1280, height: 900 },
  },
  webServer: [
    {
      command: '../.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000',
      cwd: '../backend',
      port: 8000,
      reuseExistingServer: true,
      waitUntil: 'line',
    },
    {
      command: 'npm run preview -- --port 4173 --host localhost',
      cwd: '.',
      port: 4173,
      reuseExistingServer: true,
      waitUntil: 'line',
    },
  ],
})
