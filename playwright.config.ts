import { defineConfig } from '@playwright/test';

const baseURL = process.env['APP_URL'] ?? 'http://localhost:3000';

export default defineConfig({
  testDir: 'tests',
  forbidOnly: true,
  retries: 0,
  // The only reporter: others could print or store session headers.
  // After a failure it records the state of the app and its database and queue.
  reporter: [['./src/core/outcome-reporter.ts', {
    healthUrl: `${baseURL}/api`,
    healthyPattern: /"queue_services":"ok","data_services":"ok"/,
  }]],
  use: { baseURL, trace: 'off', screenshot: 'off', video: 'off' },
  projects: [
    { name: 'setup', testMatch: '**/*.setup.ts' },
    { name: 'chatwoot', testMatch: 'chatwoot/**/*.spec.ts', dependencies: ['setup'] },
  ],
});
