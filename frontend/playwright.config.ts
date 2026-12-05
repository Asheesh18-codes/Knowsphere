import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://localhost:3101', browserName: 'chromium', channel: 'chrome' },
  workers: 1,
  timeout: 90_000,
  reporter: 'list',
});
