import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'tests',
  forbidOnly: true,
  retries: 0,
  // The only reporter: others could print or store session headers.
  reporter: './src/core/outcome-reporter.ts',
  use: { baseURL: process.env['APP_URL'] ?? 'http://localhost:3000', trace: 'off', screenshot: 'off', video: 'off' },
  projects: [
    { name: 'setup', testMatch: '**/*.setup.ts' },
    { name: 'chatwoot', testMatch: 'chatwoot/**/*.spec.ts', dependencies: ['setup'] },
  ],
});
